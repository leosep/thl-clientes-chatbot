"""
Configuration module for The Highlight Chatbot.
Handles all application settings and environment variables.
"""

import os
import secrets
from pathlib import Path


class Config:
    """Application configuration loaded from environment variables."""
    
    # Security Keys
    SECRET_KEY = os.environ.get('SECRET_KEY', secrets.token_hex(32))
    BACKEND_SECRET_KEY = os.environ.get('BACKEND_SECRET_KEY', secrets.token_hex(32))
    
    # Environment
    DEBUG = os.environ.get('DEBUG', 'false').lower() == 'true'
    HTTPS_ENABLED = os.environ.get('HTTPS_ENABLED', 'true').lower() == 'true'
    
    # WhatsApp Configuration
    WHATSAPP_ACCESS_TOKEN = os.environ.get('WHATSAPP_ACCESS_TOKEN')
    WHATSAPP_VERIFY_TOKEN = os.environ.get('WHATSAPP_VERIFY_TOKEN')
    WHATSAPP_PHONE_NUMBER_ID = os.environ.get('WHATSAPP_PHONE_NUMBER_ID')
    WHATSAPP_API_VERSION = os.environ.get('WHATSAPP_API_VERSION', 'v24.0')
    
    # OpenAI Configuration
    OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')
    
    # Database Configuration
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_USER = os.environ.get('DB_USER', 'chatbot')
    DB_PASSWORD = os.environ.get('DB_PASSWORD')
    DB_NAME = os.environ.get('DB_NAME', 'the_highlight_chatbot')
    
    @property
    def DATABASE_URI(self) -> str:
        """Build database URI from components."""
        return f'mysql+mysqlconnector://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}/{self.DB_NAME}'
    
    # Server Configuration
    BOT_PORT = int(os.environ.get('BOT_PORT', 3001))
    BACKEND_PORT = int(os.environ.get('BACKEND_PORT', 5001))
    ADMIN_PORT = int(os.environ.get('ADMIN_PORT', 8001))
    
    BOT_HOST = os.environ.get('BOT_HOST', '127.0.0.1')
    BACKEND_HOST = os.environ.get('BACKEND_HOST', '127.0.0.1')
    ADMIN_HOST = os.environ.get('ADMIN_HOST', '127.0.0.1')
    
    # URLs
    BACKEND_URL = os.environ.get('BACKEND_URL', 'http://127.0.0.1:5001')
    ADMIN_URL = os.environ.get('ADMIN_URL', 'http://127.0.0.1:8001')
    
    # SSL Configuration
    SSL_KEY_PATH = os.environ.get('SSL_KEY_PATH')
    SSL_CERT_PATH = os.environ.get('SSL_CERT_PATH')
    
    # Logging
    LOG_FILE = os.environ.get('LOG_FILE', 'request_log.json')
    
    # Session Configuration
    SESSION_LIFETIME_HOURS = int(os.environ.get('SESSION_LIFETIME_HOURS', 8))
    
    # Rate Limiting
    RATE_LIMIT_WINDOW_MS = int(os.environ.get('RATE_LIMIT_WINDOW_MS', 60000))
    RATE_LIMIT_MAX_REQUESTS = int(os.environ.get('RATE_LIMIT_MAX_REQUESTS', 30))
    
    # Login Attempts
    MAX_LOGIN_ATTEMPTS = int(os.environ.get('MAX_LOGIN_ATTEMPTS', 5))
    
    # Message Limits
    MAX_MESSAGE_LENGTH = int(os.environ.get('MAX_MESSAGE_LENGTH', 4096))
    MAX_QUESTION_LENGTH = int(os.environ.get('MAX_QUESTION_LENGTH', 4000))
    
    # Provinces (Dominican Republic)
    PROVINCES = [
        'Santo Domingo', 'Santiago', 'La Romana', 'Puerto Plata', 'San Cristóbal',
        'San Pedro de Macorís', 'La Vega', 'Hato Mayor', 'Duarte', 'Samaná'
    ]


# Singleton instance
config = Config()
