"""
Session service for The Highlight Chatbot.
Handles client session management.
"""

import logging
from datetime import datetime, timezone
from database import db
from database.models import ClientSession, User, Call
from config import config
from config.security import security

logger = logging.getLogger(__name__)


class SessionService:
    """Service for managing client sessions."""
    
    @staticmethod
    def get_session(sender_id: str) -> dict:
        """
        Get client session data.
        
        Args:
            sender_id: WhatsApp sender ID
            
        Returns:
            Session data dictionary. 'exists' is False on first contact.
            
        Raises:
            SQLAlchemyError: if the database is unavailable. Hiding it would
            make a known client look new and overwrite their name.
        """
        sender_id = security.sanitize_sender_id(sender_id)
        
        db_session = db.session
        try:
            client_session = db_session.query(ClientSession).filter_by(sender_id=sender_id).first()
            if client_session:
                return {
                    'exists': True,
                    'full_name': client_session.full_name,
                    'phone': client_session.phone,
                    'verified': client_session.is_verified
                }
            return {'exists': False, 'full_name': None, 'phone': None, 'verified': False}
        finally:
            db_session.close()
    
    @staticmethod
    def save_session(sender_id: str, full_name: str = None, phone: str = None, 
                    is_verified: bool = False) -> bool:
        """
        Save or update client session.
        
        Args:
            sender_id: WhatsApp sender ID
            full_name: Client's full name
            phone: Client's phone number
            is_verified: Verification status
            
        Returns:
            True if successful, False otherwise
        """
        sender_id = security.sanitize_sender_id(sender_id)
        if full_name:
            full_name = security.sanitize_input(full_name, 255)
        if phone:
            phone = security.sanitize_phone(phone)
        
        db_session = db.session
        try:
            client_session = db_session.query(ClientSession).filter_by(sender_id=sender_id).first()
            if client_session:
                if full_name:
                    client_session.full_name = full_name
                if phone:
                    client_session.phone = phone
                client_session.is_verified = is_verified
                client_session.last_active = datetime.now(timezone.utc)
            else:
                new_session = ClientSession(
                    sender_id=sender_id,
                    full_name=full_name,
                    phone=phone,
                    is_verified=is_verified,
                    last_active=datetime.now(timezone.utc)
                )
                db_session.add(new_session)
            db_session.commit()
            return True
        except Exception as e:
            db_session.rollback()
            logger.error(f"Error saving session: {e}")
            return False
        finally:
            db_session.close()
    
    @staticmethod
    def authenticate_user(username: str, password: str) -> User:
        """
        Authenticate user with username and password.
        
        Args:
            username: Username
            password: Password
            
        Returns:
            User object if authenticated, None otherwise
        """
        username = security.sanitize_username(username)
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            return user
        return None
    
    @staticmethod
    def get_user_by_username(username: str) -> User:
        """Get user by username."""
        username = security.sanitize_username(username)
        return User.query.filter_by(username=username).first()
    
    @staticmethod
    def create_user(username: str, password: str, role: str = 'limited',
                   province: str = None, location: str = None) -> User:
        """
        Create a new user.
        
        Args:
            username: Username
            password: Password (will be hashed)
            role: User role ('admin' or 'limited')
            province: Province
            location: Location
            
        Returns:
            Created User object
        """
        username = security.sanitize_username(username)
        role = security.validate_role(role)
        
        if province:
            province = security.sanitize_input(province, 100)
        if location:
            location = security.sanitize_input(location, 100)
        
        user = User(
            username=username,
            role=role,
            province=province,
            location=location
        )
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        return user


# Singleton instance
session_service = SessionService()
