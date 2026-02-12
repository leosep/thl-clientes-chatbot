"""
The Highlight Chatbot - Admin Panel
Flask application with modular structure.
"""

import os
import logging
from datetime import timedelta
from flask import Flask, render_template, session, request
from database import db
from database.models import User
from config import config
from routes.auth import auth_bp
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
    app = Flask(__name__)
    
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
    def whatsapp_link():
        if not session.get('logged_in') or session.get('role') != 'admin':
            return render_template('error.html', error='Access denied'), 403
        return render_template('whatsapp_link.html')
    
    @app.route('/dashboard/stats')
    def dashboard_stats():
        if not session.get('logged_in') or session.get('role') != 'admin':
            return redirect(url_for('auth.login'))
        return render_template('dashboard_stats.html')
    
    return app


def init_database(app):
    """Initialize database tables and default users."""
    with app.app_context():
        db.create_all()
        
        # Create default admin user if not exists
        if not User.query.filter_by(username='admin1').first():
            admin = User(
                username='admin1',
                role='admin'
            )
            admin.set_password(os.environ.get('ADMIN_PASSWORD', 'admin123'))
            db.session.add(admin)
        
        # Create default agent user if not exists
        if not User.query.filter_by(username='agent1').first():
            agent = User(
                username='agent1',
                role='limited'
            )
            agent.set_password(os.environ.get('AGENT_PASSWORD', 'agent123'))
            db.session.add(agent)
        
        db.session.commit()
        logger.info("Database initialized with default users")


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
