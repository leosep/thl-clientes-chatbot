"""Routes package for The Highlight Chatbot admin panel."""

from .auth import auth_bp
from .calls import calls_bp
from .users import users_bp
from .api import api_bp

__all__ = ['auth_bp', 'calls_bp', 'users_bp', 'api_bp']
