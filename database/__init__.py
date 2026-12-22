"""Database initialization and connection management."""

from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

db = SQLAlchemy()
migrate = Migrate()


def init_db(app):
    """Initialize the database with Flask app."""
    # Discard connections that MySQL closed while they were idle
    app.config.setdefault('SQLALCHEMY_ENGINE_OPTIONS', {
        'pool_pre_ping': True,
        'pool_recycle': 1800
    })
    db.init_app(app)
    migrate.init_app(app, db)
    return db


def get_db():
    """Get database instance."""
    return db
