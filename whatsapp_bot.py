"""
The Highlight WhatsApp Bot - Python Implementation
Replaces Node.js version with Flask-based implementation.

This module handles:
- WhatsApp Cloud API webhooks
- Message processing and responses
- Rate limiting
- SSL/TLS configuration
"""

import os
import sys
import hashlib
import hmac
import logging
import threading
import time
import zlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, request, jsonify, Response
import requests
from werkzeug.middleware.proxy_fix import ProxyFix

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import config
from config.security import security
from services.rate_limiter import RateLimiter

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MessageDeduplicator:
    """Remembers processed message IDs: Meta redelivers webhooks it thinks failed."""
    
    def __init__(self, max_size=10000):
        self.max_size = max_size
        self._seen = OrderedDict()
        self._lock = threading.Lock()
    
    def is_duplicate(self, message_id):
        """Register a message ID, returning True if it was already seen."""
        if not message_id:
            return False
        with self._lock:
            if message_id in self._seen:
                return True
            self._seen[message_id] = True
            if len(self._seen) > self.max_size:
                self._seen.popitem(last=False)
            return False


class OrderedWorkers:
    """Background workers that keep each sender's messages in order."""
    
    def __init__(self, count=8):
        # One thread per queue; a sender always maps to the same queue
        self._workers = [
            ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"msg-{i}")
            for i in range(count)
        ]
    
    def submit(self, key, func, *args):
        """Queue func(*args) behind the previous tasks of the same key."""
        index = zlib.crc32(str(key).encode()) % len(self._workers)
        return self._workers[index].submit(func, *args)


class WhatsAppService:
    """Service for WhatsApp Cloud API interactions."""
    
    MAX_ATTEMPTS = 3
    
    def __init__(self):
        self.access_token = config.WHATSAPP_ACCESS_TOKEN
        self.phone_number_id = config.WHATSAPP_PHONE_NUMBER_ID
        self.api_version = config.WHATSAPP_API_VERSION
        self.base_url = f"https://graph.facebook.com/{self.api_version}"
    
    def validate_credentials(self):
        """Validate that credentials are configured."""
        if not self.access_token:
            raise ValueError("WHATSAPP_ACCESS_TOKEN not configured")
        if not self.phone_number_id:
            raise ValueError("WHATSAPP_PHONE_NUMBER_ID not configured")
        if not config.WHATSAPP_VERIFY_TOKEN:
            logger.warning("WHATSAPP_VERIFY_TOKEN not configured: webhook verification will fail")
        if not config.WHATSAPP_APP_SECRET:
            logger.warning("WHATSAPP_APP_SECRET not configured: webhook calls are NOT authenticated")
    
    @staticmethod
    def is_valid_signature(payload, signature):
        """Check Meta's X-Hub-Signature-256 header (skipped without an app secret)."""
        if not config.WHATSAPP_APP_SECRET:
            return True
        expected = 'sha256=' + hmac.new(
            config.WHATSAPP_APP_SECRET.encode(), payload, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected.encode(), (signature or '').encode())
    
    def send_message(self, to, text):
        """Send text message to WhatsApp user, retrying transient failures."""
        url = f"{self.base_url}/{self.phone_number_id}/messages"
        
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        data = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": text}
        }
        
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            last_attempt = attempt == self.MAX_ATTEMPTS
            try:
                response = requests.post(url, json=data, headers=headers, timeout=10)
            except requests.exceptions.ConnectionError:
                # Read timeouts are not retried: the message may have been sent
                if last_attempt:
                    raise
            else:
                transient = response.status_code == 429 or response.status_code >= 500
                if not transient or last_attempt:
                    if not response.ok:
                        logger.error(f"WhatsApp API error {response.status_code}: {response.text[:500]}")
                    response.raise_for_status()
                    logger.info(f"Message sent to {security.mask_sensitive_data(to)}")
                    return response.json()
            time.sleep(2 ** (attempt - 1))
    
    def verify_webhook(self, mode, token, challenge):
        """Verify webhook subscription."""
        expected = config.WHATSAPP_VERIFY_TOKEN
        if mode == "subscribe" and expected and hmac.compare_digest(token.encode(), expected.encode()):
            logger.info("Webhook verified successfully")
            return challenge
        return None


class WhatsAppBot:
    """Main WhatsApp bot handler."""
    
    ERROR_MESSAGE = "Lo siento, tengo problemas para procesar tu mensaje en este momento. Por favor, inténtalo más tarde."
    # Media a client may send; reactions, system notices, etc. get no reply
    UNSUPPORTED_MEDIA = {'image', 'audio', 'video', 'document', 'sticker', 'location', 'contacts'}
    
    def __init__(self, app):
        self.app = app
        self.whatsapp = WhatsAppService()
        self.rate_limiter = RateLimiter(
            max_requests=config.RATE_LIMIT_MAX_REQUESTS,
            window_seconds=config.RATE_LIMIT_WINDOW_MS // 1000
        )
        self.deduplicator = MessageDeduplicator()
        self.workers = OrderedWorkers()
        self.backend_url = config.BACKEND_URL
        
        # Validate credentials
        self.whatsapp.validate_credentials()
        
        # Register routes
        self._register_routes()
    
    def _register_routes(self):
        """Register Flask routes."""
        
        @self.app.route('/webhook', methods=['GET'])
        def verify_webhook():
            """Webhook verification endpoint."""
            mode = request.args.get('hub.mode')
            token = request.args.get('hub.verify_token')
            challenge = request.args.get('hub.challenge')
            
            if mode and token:
                result = self.whatsapp.verify_webhook(mode, token, challenge)
                if result:
                    return Response(challenge, status=200, mimetype='text/plain')
                return Response('Forbidden', status=403)
            return Response('Bad Request', status=400)
        
        @self.app.route('/webhook', methods=['POST'])
        def receive_message():
            """
            Queue incoming messages and acknowledge right away.
            
            Meta redelivers slow webhooks, so nothing slow happens here. There
            is no limit per IP because every client arrives from Meta's IPs;
            each sender is limited in _handle_message instead.
            """
            if not self.whatsapp.is_valid_signature(
                request.get_data(), request.headers.get('X-Hub-Signature-256')
            ):
                logger.warning("Webhook call rejected: invalid signature")
                return Response('Forbidden', status=403)
            
            try:
                body = request.get_json(silent=True)
                
                # Validate request structure
                if not isinstance(body, dict) or body.get('object') != 'whatsapp_business_account':
                    return Response('Bad Request', status=400)
                
                # Process messages
                for entry in body.get('entry', []):
                    for change in entry.get('changes', []):
                        if change.get('field') == 'messages':
                            messages = change.get('value', {}).get('messages', [])
                            for message in messages:
                                self._handle_message(message)
                
                return Response('OK', status=200)
                
            except Exception as e:
                logger.error(f"Error processing webhook: {e}")
                return Response('Internal Server Error', status=500)
        
        @self.app.route('/ask', methods=['POST'])
        @self._rate_limit()
        def proxy_ask():
            """Proxy requests to backend."""
            try:
                data = request.get_json(silent=True)
                question = data.get('question') if isinstance(data, dict) else None
                
                if not isinstance(question, str) or not question.strip():
                    return jsonify({"answer": "Por favor, ingresa un mensaje válido."}), 400
                
                # This endpoint is public: the prefix stops a web user from
                # posing as a WhatsApp client by sending their phone number
                sender = security.sanitize_sender_id(data.get('sender'))
                if not sender:
                    return jsonify({"answer": "Missing or invalid sender"}), 400
                if not sender.startswith('web_'):
                    sender = f"web_{sender}"
                
                return jsonify({"answer": self._ask_backend(question[:4096], sender)})
                
            except (requests.exceptions.RequestException, ValueError) as e:
                logger.error(f"Error proxying to backend: {e}")
                return jsonify({"answer": self.ERROR_MESSAGE}), 502
        
        @self.app.route('/status', methods=['GET'])
        def status():
            """Health check endpoint."""
            return jsonify({
                "status": "healthy",
                "service": "whatsapp-bot",
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
    
    def _rate_limit(self):
        """Decorator for rate limiting."""
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                client_ip = request.remote_addr
                
                if not self.rate_limiter.is_allowed(client_ip):
                    logger.warning(f"Rate limit exceeded for {client_ip}")
                    return jsonify({
                        "error": "Too many requests. Please try again later."
                    }), 429
                
                return f(*args, **kwargs)
            return decorated_function
        return decorator
    
    def _ask_backend(self, question, sender):
        """Get the chatbot's answer from the backend."""
        response = requests.post(
            f"{self.backend_url}/ask",
            json={"question": question, "sender": sender},
            timeout=config.BACKEND_TIMEOUT
        )
        response.raise_for_status()
        answer = response.json().get('answer')
        if not answer:
            raise ValueError("Backend returned no answer")
        return answer
    
    def _handle_message(self, message):
        """Filter an incoming message and queue it for processing."""
        sender_id = security.sanitize_sender_id(message.get('from'))
        if not sender_id or self.deduplicator.is_duplicate(message.get('id')):
            return
        
        if not self.rate_limiter.is_allowed(sender_id):
            logger.warning(f"Rate limit exceeded for {security.mask_sensitive_data(sender_id)}")
            return
        
        message_type = message.get('type')
        if message_type == 'text':
            text_body = (message.get('text') or {}).get('body', '')
            self.workers.submit(sender_id, self._process_text_message, sender_id, text_body)
        elif message_type in self.UNSUPPORTED_MEDIA:
            self.workers.submit(
                sender_id, self._send_message, sender_id,
                "Por ahora solo puedo leer mensajes de texto. ¿Podrías escribirme tu consulta?"
            )
    
    def _process_text_message(self, sender_id, text_body):
        """Answer a text message (runs in a background worker)."""
        try:
            logger.info(f"Received message from {security.mask_sensitive_data(sender_id)} ({len(text_body)} chars)")
            
            text_body = security.sanitize_input(text_body, config.MAX_MESSAGE_LENGTH)
            if not text_body:
                self._send_message(sender_id, "Por favor, ingresa un mensaje válido.")
                return
            
            try:
                answer = self._ask_backend(text_body, sender_id)
            except (requests.exceptions.RequestException, ValueError) as e:
                logger.error(f"Error communicating with backend: {e}")
                answer = self.ERROR_MESSAGE
            
            self._send_message(sender_id, answer)
            
        except Exception as e:
            logger.exception(f"Error processing message: {e}")
    
    def _send_message(self, to, text):
        """Send message to WhatsApp user, split if it exceeds the limit."""
        try:
            for part in split_message(text, config.MAX_MESSAGE_LENGTH):
                self.whatsapp.send_message(to, part)
        except Exception as e:
            logger.error(f"Error sending message to {security.mask_sensitive_data(to)}: {e}")


def split_message(text, limit):
    """Split text into parts of at most `limit` characters, at line or word breaks."""
    parts = []
    text = text.strip()
    while len(text) > limit:
        cut = text.rfind('\n', 1, limit)
        if cut == -1:
            cut = text.rfind(' ', 1, limit)
        if cut == -1:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


def create_app():
    """Create and configure the WhatsApp bot Flask application."""
    app = Flask(__name__)
    if config.TRUSTED_PROXIES:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=config.TRUSTED_PROXIES)
    
    # Security headers
    @app.after_request
    def add_security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        return response
    
    # Initialize bot
    WhatsAppBot(app)
    
    logger.info("WhatsApp Bot initialized successfully")
    
    return app


# Create application
app = create_app()


if __name__ == "__main__":
    logger.info("Starting The Highlight WhatsApp Bot...")
    app.run(
        host=config.BOT_HOST,
        port=config.BOT_PORT,
        debug=config.DEBUG
    )
