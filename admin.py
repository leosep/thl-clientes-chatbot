"""
The Highlight Chatbot - Admin Panel
Flask application with modular structure.
"""

import os
import logging
from datetime import timedelta
from flask import Flask, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix
from database import db
from database.models import ClientInteraction, User
from config import config
from routes.auth import auth_bp, admin_required
from routes.calls import calls_bp
from routes.users import users_bp
from routes.api import api_bp

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_app(test_config=None):
    """Application factory for Flask app."""
    app = Flask(__name__, template_folder='web/templates', static_folder='web/static')
    if config.TRUSTED_PROXIES:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=config.TRUSTED_PROXIES)
    
    # Load configuration
    app.config['SECRET_KEY'] = config.SECRET_KEY
    app.config['SQLALCHEMY_DATABASE_URI'] = config.DATABASE_URI
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # Session configuration
    app.config['SESSION_COOKIE_NAME'] = 'th_highlight_session'
    app.config['SESSION_COOKIE_SECURE'] = config.HTTPS_ENABLED
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=config.SESSION_LIFETIME_HOURS)
    
    # Override with test config if provided
    if test_config:
        app.config.update(test_config)
    
    # Initialize database with migrations
    from database import init_db
    init_db(app)
    
    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(calls_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(api_bp)
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return render_template('error.html', error='Page not found'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        logger.error(f"Internal error: {error}")
        return render_template('error.html', error='Internal server error'), 500
    
    # Context processors
    @app.context_processor
    def inject_config():
        return {
            'app_name': 'The Highlight',
            'debug': config.DEBUG
        }
    
    # Additional routes
    @app.route('/whatsapp_link')
    @admin_required
    def whatsapp_link():
        return render_template('whatsapp_link.html')
    
    @app.route('/dashboard/stats')
    @admin_required
    def dashboard_stats():
        return render_template('dashboard_stats.html')
    
    @app.route('/logs')
    @admin_required
    def log_viewer():
        """Conversation history, newest first."""
        search_query = request.args.get('q', '').strip()
        query = ClientInteraction.query
        if search_query:
            query = query.filter(db.or_(*(
                column.icontains(search_query, autoescape=True) for column in (
                    ClientInteraction.sender_id, ClientInteraction.full_name,
                    ClientInteraction.question, ClientInteraction.category
                )
            )))
        pagination = query.order_by(ClientInteraction.timestamp.desc()).paginate(
            page=request.args.get('page', 1, type=int), per_page=20, error_out=False
        )
        return render_template(
            'log_viewer.html', logs=pagination.items, page=pagination.page,
            total_pages=max(1, pagination.pages), search_query=search_query
        )
    
    return app


def init_database(app):
    """Initialize database tables and default users."""
    with app.app_context():
        db.create_all()
        
        # Create the default users if missing. There is no fallback password:
        # a well-known one would leave the panel open to anybody.
        for username, role, variable in (
            ('admin1', 'admin', 'ADMIN_PASSWORD'),
            ('agent1', 'limited', 'AGENT_PASSWORD')
        ):
            if User.query.filter_by(username=username).first():
                continue
            password = os.environ.get(variable)
            if not password:
                logger.warning("User '%s' not created: set %s and restart", username, variable)
                continue
            user = User(username=username, role=role)
            user.set_password(password)
            db.session.add(user)
        
        db.session.commit()
        logger.info("Database initialized")


# Create application instance
app = create_app()


if __name__ == '__main__':
    logger.info("Starting The Highlight Admin Panel...")
    init_database(app)
    app.run(
        debug=config.DEBUG,
        host=config.ADMIN_HOST,
        port=config.ADMIN_PORT
    )
