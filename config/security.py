"""
Security utilities for The Highlight Chatbot.
Provides input sanitization, validation, and security helpers.
"""

import re
from typing import Optional


class SecurityUtils:
    """Security utility methods for the application."""
    
    # Dangerous characters that should be removed
    DANGEROUS_CHARS = re.compile(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]')
    
    # SQL injection patterns to detect
    SQL_PATTERNS = re.compile(
        r'(\b(SELECT|INSERT|UPDATE|DELETE|DROP|UNION|ALTER|CREATE|TRUNCATE)\b)',
        re.IGNORECASE
    )
    
    @staticmethod
    def sanitize_input(text: str, max_length: int = 1000) -> str:
        """
        Remove control characters and limit the length of user input.
        
        HTML is deliberately not escaped here: that belongs to the output
        (Jinja and chat.js do it). Escaping on input corrupted names such as
        O'Brien in WhatsApp messages.
        
        Args:
            text: The input text to sanitize
            max_length: Maximum allowed length
            
        Returns:
            Sanitized text string
        """
        if not isinstance(text, str):
            return ""
        
        # Remove control characters
        sanitized = SecurityUtils.DANGEROUS_CHARS.sub('', text)
        
        return sanitized.strip()[:max_length]
    
    @staticmethod
    def sanitize_sender_id(sender_id: str) -> str:
        """Sanitize WhatsApp sender ID."""
        if not isinstance(sender_id, str):
            return ""
        # Letters must be kept: dropping them made different web users collide
        cleaned = re.sub(r'[^A-Za-z0-9@._\-]', '', sender_id)
        return cleaned[:200]
    
    @staticmethod
    def sanitize_phone(phone: str) -> str:
        """Sanitize phone number."""
        if not phone:
            return ""
        # Allow digits, dashes, parentheses, and +
        cleaned = re.sub(r'[^\d\-\(\)\+]', '', phone)
        return cleaned[:50]
    
    @staticmethod
    def sanitize_username(username: str) -> str:
        """Sanitize username (alphanumeric and underscore only)."""
        if not username:
            return ""
        cleaned = re.sub(r'[^\w]', '', username)
        return cleaned[:50]
    
    @staticmethod
    def extract_phone_from_sender(sender_id: str) -> str:
        """Extract phone number from WhatsApp sender ID."""
        phone_raw = (sender_id or '').split('@')[0]
        if not phone_raw.isdigit():
            return ""  # e.g. web chat users have no phone
        if '@' not in sender_id:
            return phone_raw
        
        if phone_raw.startswith('1') and len(phone_raw) == 11:
            phone_raw = phone_raw[1:]
        if len(phone_raw) == 10:
            phone = f"{phone_raw[:3]}-{phone_raw[3:6]}-{phone_raw[6:]}"
        else:
            phone = phone_raw
        return phone
    
    @staticmethod
    def validate_role(role: str) -> str:
        """Validate user role."""
        if role not in ['admin', 'limited']:
            return 'limited'
        return role
    
    @staticmethod
    def validate_status(status: str) -> str:
        """Validate call status."""
        valid_statuses = ['Pending', 'In Progress', 'Resolved', 'Cancelled']
        if status not in valid_statuses:
            return 'Pending'
        return status
    
    @staticmethod
    def check_password_strength(password: str) -> tuple[bool, str]:
        """
        Check password strength.
        
        Returns:
            Tuple of (is_strong, message)
        """
        if len(password) < 8:
            return False, "Password must be at least 8 characters"
        
        # Could add more checks here (uppercase, numbers, symbols)
        return True, "Password is valid"
    
    @staticmethod
    def mask_sensitive_data(data: str, visible_chars: int = 4) -> str:
        """Mask sensitive data for logging."""
        if len(data) <= visible_chars:
            return '*' * len(data)
        return data[:visible_chars] + '*' * (len(data) - visible_chars)


# Singleton instance
security = SecurityUtils()
