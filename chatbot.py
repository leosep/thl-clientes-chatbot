"""
The Highlight Chatbot - Backend API
Handles chatbot interactions with OpenAI and client sessions.
"""

import os
import sys
import logging
from datetime import datetime, timezone
from flask import Flask, request, jsonify, session

# Add parent directories to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import config
from config.security import security
from database import db, migrate
from database.models import ClientSession, ClientInteraction
from services.openai_service import openai_service
from services.session_service import session_service
from services.call_service import call_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_app():
    """Create and configure the chatbot application."""
    app = Flask(__name__)
    
    # Configuration
    app.secret_key = config.BACKEND_SECRET_KEY
    app.config['SESSION_COOKIE_SECURE'] = config.HTTPS_ENABLED
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = config.DATABASE_URI
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # Initialize database with migrations
    from database import init_db
    init_db(app)
    
    @app.route("/ask", methods=["POST"])
    def ask():
        """Main chatbot endpoint."""
        try:
            # Validate content type
            if not request.is_json:
                return jsonify({"answer": "Content-Type must be application/json"}), 400
            
            data = request.json
            question = data.get("question", "")
            sender_id = data.get("sender", "unknown")
            
            # Sanitize inputs
            question = security.sanitize_input(question, config.MAX_QUESTION_LENGTH)
            sender_id = security.sanitize_sender_id(sender_id)
            
            if not question:
                return jsonify({"answer": "Por favor, haz una pregunta."}), 400
            
            # Get session data
            session_data = session_service.get_session(sender_id)
            full_name = session_data.get('full_name')
            phone = session_data.get('phone')
            is_verified = session_data.get('verified', False)
            
            # Handle verification flow
            verification_result, category, should_log = handle_verification_flow(
                question, sender_id, session_data
            )
            if verification_result:
                response_text = verification_result
                if should_log:
                    call_service.log_interaction(
                        sender_id, question, response_text, category, full_name, phone
                    )
                    call_service.log_to_json(sender_id, question, response_text, category)
                return jsonify({"answer": response_text})
            
            # Get interaction context
            context_type = get_interaction_context(question, full_name)
            
            if context_type == 'schedule_call':
                response_text, category = handle_scheduled_call(sender_id, full_name, phone)
            elif context_type == 'openai':
                try:
                    # Search for similar content
                    context = openai_service.get_response(question, "")
                    response_text = openai_service.format_response(context)
                    category = "OpenAI Response"
                except Exception as e:
                    logger.error(f"OpenAI error: {e}")
                    response_text = "❌ Disculpa, no pude obtener una respuesta. Por favor, inténtalo de nuevo."
                    category = "OpenAI Error"
            else:
                response_text = context_type
                category = "General"
            
            # Log interaction
            call_service.log_interaction(
                sender_id, question, response_text, category, full_name, phone
            )
            call_service.log_to_json(sender_id, question, response_text, category)
            
            return jsonify({"answer": response_text})
            
        except Exception as e:
            logger.error(f"Error in /ask: {e}")
            return jsonify({"answer": "Lo siento, ocurrió un error. Por favor, inténtalo más tarde."}), 500
    
    @app.route("/client_history/<sender_id>", methods=["GET"])
    def get_client_history(sender_id):
        """Get client interaction history."""
        sender_id = security.sanitize_sender_id(sender_id)
        
        with app.app_context():
            interactions = ClientInteraction.query.filter_by(
                sender_id=sender_id
            ).order_by(ClientInteraction.timestamp.desc()).limit(100).all()
            
            history = [{
                "timestamp": datetime.now(timezone.utc).isoformat() if i.timestamp else None,
                "question": i.question[:500],
                "answer": i.answer[:500],
                "category": i.category
            } for i in interactions]
            
            return jsonify({"history": history})
    
    @app.route("/health")
    def health():
        """Health check endpoint."""
        return jsonify({
            "status": "healthy",
            "service": "chatbot-backend",
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
    
    return app


def get_interaction_context(question: str, full_name: str = None) -> str:
    """Generate context-aware response based on user input."""
    lower_q = question.lower().strip()
    
    # Welcome messages
    if 'hola' in lower_q or 'saludos' in lower_q:
        if full_name:
            return f"👋 ¡Hola, {full_name}!\n\nSoy Aura, tu Asistente Virtual de The Highlight. ¿En qué puedo ayudarte hoy?"
        return "👋 ¡Hola!\n\nSoy Aura, tu Asistente Virtual de The Highlight. Para ayudarte mejor, necesito verificar tu identidad. ¿Cuál es tu nombre completo?"
    
    # Call scheduling keywords
    scheduling_keywords = ['agendar', 'llamada', 'hablar', 'contactar', 'representante', 'necesito ayuda']
    if any(kw in lower_q for kw in scheduling_keywords):
        return 'schedule_call'
    
    # Default to OpenAI for product questions
    return 'openai'


def handle_verification_flow(question: str, sender_id: str, session_data: dict) -> tuple:
    """Handle client verification flow."""
    full_name = session_data.get('full_name')
    is_verified = session_data.get('verified', False)
    
    if not is_verified or not full_name:
        if not full_name:
            if 'hola' in question.lower():
                return (
                    "👋 ¡Hola!\n\nSoy Aura, tu Asistente Virtual de The Highlight. Para poder ayudarte, necesito verificar tu identidad. ¿Cuál es tu nombre completo?",
                    "Welcome/Name Request",
                    False
                )
            else:
                # Assume message is the name
                full_name = question.strip()
                session_service.save_session(sender_id, full_name=full_name, is_verified=True)
                phone = security.extract_phone_from_sender(sender_id)
                session_service.save_session(sender_id, full_name=full_name, phone=phone, is_verified=True)
                return (
                    f"¡Gracias, {full_name}! 🎉\n\nTu información ha sido registrada correctamente. ¿En qué puedo ayudarte?",
                    "Identity Verified",
                    True
                )
        else:
            return (
                f"¡Hola de nuevo, {full_name}! ¿En qué puedo ayudarte?",
                "Welcome Back",
                True
            )
    
    return None, None, True


def handle_scheduled_call(sender_id: str, full_name: str, phone: str) -> tuple:
    """Handle call scheduling."""
    try:
        call_service.schedule_call(
            sender_id=sender_id,
            full_name=full_name,
            phone=phone,
            preferred_time='Lo antes posible'
        )
        return (
            f"✅ ¡Perfecto, {full_name}!\n\nHemos agendado tu solicitud. Un representante te contactará lo antes posible.",
            "Schedule Call - Success"
        )
    except Exception as e:
        logger.error(f"Error scheduling call: {e}")
        return (
            "❌ Lo siento, no pude agendar la llamada. Por favor, inténtalo más tarde.",
            "Schedule Call - Error"
        )


# Create application
app = create_app()


if __name__ == "__main__":
    logger.info("Starting The Highlight Chatbot Backend...")
    app.run(
        debug=config.DEBUG,
        host=config.BACKEND_HOST,
        port=config.BACKEND_PORT
    )
