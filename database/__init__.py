"""Database initialization and connection management."""

from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

db = SQLAlchemy()
migrate = Migrate()


def init_db(app):
    """Initialize the database with Flask app."""
    db.init_app(app)
    migrate.init_app(app, db)
    return db


def get_db():
    """Get database instance."""
    return db
