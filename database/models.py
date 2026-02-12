"""Database models for The Highlight Chatbot."""

from datetime import datetime, timezone
from database import db
from werkzeug.security import generate_password_hash, check_password_hash


class User(db.Model):
    """User model for admin panel."""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='limited')
    province = db.Column(db.String(100))
    location = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    assigned_calls = db.relationship('Call', backref='assigned_user', 
                                       foreign_keys='Call.assigned_to')
    resolved_calls = db.relationship('Call', backref='resolved_user',
                                     foreign_keys='Call.resolved_by')
    
    def set_password(self, password: str):
        """Set password with hashing."""
        self.password = generate_password_hash(password)
    
    def check_password(self, password: str) -> bool:
        """Check password against hash."""
        return check_password_hash(self.password, password)
    
    def is_admin(self) -> bool:
        """Check if user is admin."""
        return self.role == 'admin'
    
    def to_dict(self) -> dict:
        """Convert user to dictionary."""
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'province': self.province,
            'location': self.location
        }


class Call(db.Model):
    """Call/session model for tracking client interactions."""
    __tablename__ = 'calls'
    
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(200), nullable=False)
    client_code = db.Column(db.String(50))
    phone = db.Column(db.String(50), nullable=False)
    office = db.Column(db.String(200))
    client_location = db.Column(db.String(200))
    preferred_time = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(50), default='Pending')
    resolution = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    resolved_at = db.Column(db.DateTime)
    assigned_to = db.Column(db.Integer, db.ForeignKey('users.id'))
    resolved_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    def is_resolved(self) -> bool:
        """Check if call is resolved."""
        return self.status == 'Resolved'
    
    def to_dict(self) -> dict:
        """Convert call to dictionary."""
        return {
            'id': self.id,
            'sender_id': self.sender_id,
            'full_name': self.full_name,
            'phone': self.phone,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None
        }


class ClientUser(db.Model):
    """Client user model for chatbot sessions."""
    __tablename__ = 'client_users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='limited')
    province = db.Column(db.String(100))
    location = db.Column(db.String(100))
    
    def set_password(self, password: str):
        """Set password with hashing."""
        self.password = generate_password_hash(password)
    
    def check_password(self, password: str) -> bool:
        """Check password against hash."""
        return check_password_hash(self.password, password)


class ClientCall(db.Model):
    """Client call model for chatbot interactions."""
    __tablename__ = 'client_calls'
    
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(200), nullable=False)
    client_code = db.Column(db.String(50))
    phone = db.Column(db.String(50), nullable=False)
    office = db.Column(db.String(200))
    client_location = db.Column(db.String(200))
    preferred_time = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(50), default='Pending')
    resolution = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    resolved_at = db.Column(db.DateTime)
    assigned_to = db.Column(db.Integer, db.ForeignKey('client_users.id'))
    resolved_by = db.Column(db.Integer, db.ForeignKey('client_users.id'))


class ClientInteraction(db.Model):
    """Client interaction model for logging conversations."""
    __tablename__ = 'client_interactions'
    
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(200))
    phone = db.Column(db.String(50))
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(100), default='General')
    timestamp = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    def to_dict(self) -> dict:
        """Convert interaction to dictionary."""
        return {
            'id': self.id,
            'sender_id': self.sender_id,
            'question': self.question,
            'answer': self.answer,
            'category': self.category,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None
        }


class ClientSession(db.Model):
    """Client session model for tracking verification state."""
    __tablename__ = 'client_sessions'
    
    sender_id = db.Column(db.String(255), primary_key=True)
    full_name = db.Column(db.String(255))
    phone = db.Column(db.String(50))
    is_verified = db.Column(db.Boolean, default=False)
    last_active = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    def is_verified_user(self) -> bool:
        """Check if session is verified."""
        return self.is_verified
    
    def update_activity(self):
        """Update last active timestamp."""
        self.last_active = datetime.now(timezone.utc)
