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
import json
import logging
import secrets
import time
from datetime import datetime, timezone, timedelta
from functools import wraps
from flask import Flask, request, jsonify, Response
import requests

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class RateLimiter:
    """In-memory rate limiter for request throttling."""
    
    def __init__(self, max_requests=30, window_seconds=60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = {}  # {ip: [timestamps]}
    
    def is_allowed(self, identifier):
        """Check if request is allowed for given identifier."""
        now = time.time()
        
        if identifier not in self.requests:
            self.requests[identifier] = []
        
        # Remove old requests outside window
        self.requests[identifier] = [
            ts for ts in self.requests[identifier]
            if now - ts < self.window_seconds
        ]
        
        # Check if under limit
        if len(self.requests[identifier]) >= self.max_requests:
            return False
        
        # Add current request
        self.requests[identifier].append(now)
        return True
    
    def get_remaining(self, identifier):
        """Get remaining requests for identifier."""
        now = time.time()
        
        if identifier not in self.requests:
            return self.max_requests
        
        self.requests[identifier] = [
            ts for ts in self.requests[identifier]
            if now - ts < self.window_seconds
        ]
        
        return max(0, self.max_requests - len(self.requests[identifier]))


class WhatsAppService:
    """Service for WhatsApp Cloud API interactions."""
    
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
    
    def send_message(self, to, text):
        """Send text message to WhatsApp user."""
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
        
        try:
            response = requests.post(url, json=data, headers=headers, timeout=10)
            response.raise_for_status()
            logger.info(f"Message sent to {to}: {response.json()}")
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Error sending message: {e}")
            raise
    
    def verify_webhook(self, mode, token, challenge):
        """Verify webhook subscription."""
        if mode == "subscribe" and token == config.WHATSAPP_VERIFY_TOKEN:
            logger.info("Webhook verified successfully")
            return challenge
        return None


class WhatsAppBot:
    """Main WhatsApp bot handler."""
    
    def __init__(self, app):
        self.app = app
        self.whatsapp = WhatsAppService()
        self.rate_limiter = RateLimiter(
            max_requests=config.RATE_LIMIT_MAX_REQUESTS,
            window_seconds=config.RATE_LIMIT_WINDOW_MS // 1000
        )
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
                    return Response(challenge, status=200)
                return Response('Forbidden', status=403)
            return Response('Bad Request', status=400)
        
        @self.app.route('/webhook', methods=['POST'])
        @self._rate_limit()
        def receive_message():
            """Handle incoming messages."""
            try:
                body = request.get_json()
                
                # Validate request structure
                if not body or body.get('object') != 'whatsapp_business_account':
                    return Response('Bad Request', status=400)
                
                # Process messages
                for entry in body.get('entry', []):
                    for change in entry.get('changes', []):
                        if change.get('field') == 'messages':
                            messages = change.get('value', {}).get('messages', [])
                            for message in messages:
                                if message.get('type') == 'text':
                                    self._process_text_message(message)
                
                return Response('OK', status=200)
                
            except Exception as e:
                logger.error(f"Error processing webhook: {e}")
                return Response('Internal Server Error', status=500)
        
        @self.app.route('/ask', methods=['POST'])
        @self._rate_limit()
        def proxy_ask():
            """Proxy requests to backend."""
            try:
                data = request.get_json()
                
                if not data or 'question' not in data:
                    return jsonify({"answer": "Missing question parameter"}), 400
                
                # Sanitize inputs
                question = data.get('question', '')[:4096]
                sender = data.get('sender', 'web_user')
                
                # Forward to backend
                response = requests.post(
                    f"{self.backend_url}/ask",
                    json={"question": question, "sender": sender},
                    timeout=10
                )
                response.raise_for_status()
                
                return jsonify(response.json())
                
            except requests.exceptions.RequestException as e:
                logger.error(f"Error proxying to backend: {e}")
                return jsonify({
                    "answer": "Sorry, I'm having trouble processing your request. Please try again later."
                }), 500
        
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
    
    def _process_text_message(self, message):
        """Process incoming text message."""
        try:
            sender_id = message.get('from')
            text_body = message.get('text', {}).get('body', '')
            
            logger.info(f"Received message from {sender_id}: {text_body[:100]}...")
            
            # Sanitize inputs
            sender_id = ''.join(c for c in sender_id if c.isalnum() or c in '@-._')[:255]
            text_body = ''.join(c for c in text_body if ord(c) >= 32 or c in '\n\t')[:4096]
            
            if not text_body:
                self._send_message(sender_id, "Por favor, ingresa un mensaje válido.")
                return
            
            # Forward to backend
            try:
                response = requests.post(
                    f"{self.backend_url}/ask",
                    json={"question": text_body, "sender": sender_id},
                    timeout=10
                )
                response.raise_for_status()
                answer = response.json().get('answer', '')
            except requests.exceptions.RequestException as e:
                logger.error(f"Error communicating with backend: {e}")
                answer = "Hola! I'm having trouble processing your request right now. Please try again later."
            
            # Send response
            self._send_message(sender_id, answer)
            
        except Exception as e:
            logger.error(f"Error processing message: {e}")
    
    def _send_message(self, to, text):
        """Send message to WhatsApp user."""
        try:
            # Sanitize message
            text = ''.join(c for c in text if ord(c) >= 32 or c in '\n\t')[:4096]
            self.whatsapp.send_message(to, text)
        except Exception as e:
            logger.error(f"Error sending message to {to}: {e}")


def create_app():
    """Create and configure the WhatsApp bot Flask application."""
    app = Flask(__name__)
    
    # Security headers
    @app.after_request
    def add_security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        return response
    
    # Initialize bot
    bot = WhatsAppBot(app)
    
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
