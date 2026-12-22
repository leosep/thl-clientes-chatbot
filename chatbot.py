"""
The Highlight Chatbot - Backend API
Handles chatbot interactions with OpenAI and client sessions.
"""

import os
import re
import sys
import logging
from datetime import datetime, timezone
from flask import Flask, request, jsonify
from sqlalchemy import text

# Add parent directories to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import config
from config.security import security
from database import db
from database.models import ClientInteraction
from services.document_service import document_service
from services.openai_service import openai_service
from services.session_service import session_service
from services.call_service import call_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


GREETING_RE = re.compile(
    r'^(hola+|saludos|buen[oa]s?( (d[ií]as?|tardes?|noches?))?)'
    r'( (hola|aura|buen[oa]s?( (d[ií]as?|tardes?|noches?))?))*$'
)
SCHEDULING_RE = re.compile(
    r'\b(agendar|llamadas?|ll[aá]m[ae]n?me|hablar|contactar|representante|necesito ayuda)\b'
)
# Words that show up in requests but not in people's names
NOT_A_NAME_RE = re.compile(
    r'\b(quiero|quisiera|necesito|cu[aá]nto|cu[aá]l|qu[eé]|c[oó]mo|d[oó]nde|cu[aá]ndo|'
    r'precios?|informaci[oó]n|info|servicios?|ayuda|gracias|agendar|llamada|cita|'
    r'hola|buen[oa]s|saludos|si|no|ok)\b'
)
NAME_INTRO_RE = re.compile(
    r'^(hola[,!. ]+)?((yo )?soy|me llamo|mi nombre( completo)? es)\s+', re.IGNORECASE
)


def create_app(test_config=None):
    """Create and configure the chatbot application."""
    app = Flask(__name__)
    
    # Configuration
    app.secret_key = config.BACKEND_SECRET_KEY
    app.config['SESSION_COOKIE_SECURE'] = config.HTTPS_ENABLED
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = config.DATABASE_URI
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    if test_config:
        app.config.update(test_config)
    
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
            
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify({"answer": "Invalid JSON body"}), 400
            
            question = data.get("question", "")
            sender_id = data.get("sender")
            
            # Sanitize inputs
            question = security.sanitize_input(question, config.MAX_QUESTION_LENGTH)
            sender_id = security.sanitize_sender_id(sender_id)
            
            if not question:
                return jsonify({"answer": "Por favor, haz una pregunta."}), 400
            
            # A shared default sender would mix up the data of different clients
            if not sender_id:
                return jsonify({"answer": "Missing or invalid sender"}), 400
            
            # Get session data
            session_data = session_service.get_session(sender_id)
            full_name = session_data.get('full_name')
            phone = session_data.get('phone')
            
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
                    answer = openai_service.get_response(question, document_service.get_context())
                    response_text = openai_service.format_response(answer)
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
            logger.exception(f"Error in /ask: {e}")
            db.session.rollback()
            return jsonify({"answer": "Lo siento, ocurrió un error. Por favor, inténtalo más tarde."}), 500
    
    @app.route("/client_history/<sender_id>", methods=["GET"])
    def get_client_history(sender_id):
        """Get client interaction history."""
        sender_id = security.sanitize_sender_id(sender_id)
        
        interactions = ClientInteraction.query.filter_by(
            sender_id=sender_id
        ).order_by(ClientInteraction.timestamp.desc()).limit(100).all()
        
        history = [{
            "timestamp": i.timestamp.isoformat() if i.timestamp else None,
            "question": i.question[:500],
            "answer": i.answer[:500],
            "category": i.category
        } for i in interactions]
        
        return jsonify({"history": history})
    
    @app.route("/health")
    def health():
        """Health check endpoint. Returns 503 if the database is unavailable."""
        try:
            db.session.execute(text('SELECT 1'))
            healthy = True
        except Exception as e:
            db.session.rollback()
            logger.error(f"Health check failed: {e}")
            healthy = False
        
        return jsonify({
            "status": "healthy" if healthy else "unhealthy",
            "service": "chatbot-backend",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }), 200 if healthy else 503
    
    return app


def get_interaction_context(question: str, full_name: str = None) -> str:
    """Generate context-aware response based on user input."""
    lower_q = question.lower().strip()
    
    # Only a bare greeting: "hola, ¿qué precio tiene...?" deserves an answer
    if GREETING_RE.match(' '.join(re.findall(r'\w+', lower_q))):
        if full_name:
            return f"👋 ¡Hola, {full_name}!\n\nSoy Aura, tu Asistente Virtual de The Highlight. ¿En qué puedo ayudarte hoy?"
        return "👋 ¡Hola!\n\nSoy Aura, tu Asistente Virtual de The Highlight. Para ayudarte mejor, necesito verificar tu identidad. ¿Cuál es tu nombre completo?"
    
    # Call scheduling keywords
    if SCHEDULING_RE.search(lower_q):
        return 'schedule_call'
    
    # Default to OpenAI for product questions
    return 'openai'


def parse_name(message: str):
    """Extract the client's name from a message, or None if it does not look like one."""
    name = NAME_INTRO_RE.sub('', message.strip()).strip(' .,!')
    words = name.split()
    if not 1 <= len(words) <= 6 or len(name) > 100:
        return None
    if not all(c.isalpha() or c in " .'’-" for c in name) or not any(c.isalpha() for c in name):
        return None
    if NOT_A_NAME_RE.search(name.lower()):
        return None
    return name


def handle_verification_flow(question: str, sender_id: str, session_data: dict) -> tuple:
    """
    Ask for the client's name before anything else.
    
    Returns:
        Tuple of (response or None if already identified, category, should_log)
    """
    if session_data.get('full_name') and session_data.get('verified'):
        return None, None, True
    
    # On first contact the name has not been requested yet, so only an explicit
    # introduction ("soy Ana") counts; afterwards the whole message may be the name.
    introduced = NAME_INTRO_RE.match(question.strip())
    name = parse_name(question) if session_data.get('exists') or introduced else None
    
    if name:
        phone = security.extract_phone_from_sender(sender_id)
        if not session_service.save_session(sender_id, full_name=name, phone=phone, is_verified=True):
            raise RuntimeError("Could not save client session")
        return (
            f"¡Gracias, {name}! 🎉\n\nTu información ha sido registrada correctamente. ¿En qué puedo ayudarte?",
            "Identity Verified",
            True
        )
    
    if not session_data.get('exists'):
        if not session_service.save_session(sender_id):
            raise RuntimeError("Could not save client session")
        return (
            "👋 ¡Hola!\n\nSoy Aura, tu Asistente Virtual de The Highlight. Para poder ayudarte, necesito verificar tu identidad. ¿Cuál es tu nombre completo?",
            "Welcome/Name Request",
            False
        )
    
    return (
        "Para poder ayudarte necesito primero tu nombre. Por favor, escríbeme solo tu nombre completo (por ejemplo: Ana Pérez).",
        "Name Request",
        False
    )


def handle_scheduled_call(sender_id: str, full_name: str, phone: str) -> tuple:
    """Handle call scheduling."""
    try:
        if call_service.get_open_call(sender_id):
            return (
                f"📞 {full_name}, ya tenemos tu solicitud registrada. Un representante te contactará lo antes posible.",
                "Schedule Call - Already Pending"
            )
        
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
