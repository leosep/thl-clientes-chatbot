"""
Call service for The Highlight Chatbot.
Handles call/session management and scheduling.
"""

import json
import os
import logging
import threading
from datetime import datetime, timezone
from database import db
from database.models import Call, User, ClientInteraction
from config import config
from config.security import security

logger = logging.getLogger(__name__)

_json_log_lock = threading.Lock()


class CallService:
    """Service for managing calls and interactions."""
    
    @staticmethod
    def schedule_call(sender_id: str, full_name: str, phone: str,
                     preferred_time: str, agent_id: int = None) -> Call:
        """
        Schedule a new call.
        
        Args:
            sender_id: WhatsApp sender ID
            full_name: Client's full name
            phone: Phone number
            preferred_time: Preferred call time
            agent_id: Agent to assign to
            
        Returns:
            Created Call object
        """
        sender_id = security.sanitize_sender_id(sender_id)
        full_name = security.sanitize_input(full_name, 200)
        phone = security.sanitize_phone(phone)
        preferred_time = security.sanitize_input(preferred_time, 100)
        
        # Find an agent if not specified
        if not agent_id:
            agent = User.query.filter_by(role='limited').first()
            if agent:
                agent_id = agent.id
        
        call = Call(
            sender_id=sender_id,
            full_name=full_name,
            phone=phone,
            preferred_time=preferred_time,
            assigned_to=agent_id,
            status='Pending'
        )
        
        db.session.add(call)
        CallService._commit()
        return call
    
    @staticmethod
    def _commit():
        """Commit, leaving the session usable if it fails."""
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
    
    @staticmethod
    def get_open_call(sender_id: str):
        """Get the client's unresolved call request, if any."""
        return Call.query.filter(
            Call.sender_id == security.sanitize_sender_id(sender_id),
            Call.status.in_(['Pending', 'In Progress'])
        ).first()
    
    @staticmethod
    def update_call_status(call_id: int, status: str, 
                          resolution: str = None,
                          resolved_by: int = None) -> Call:
        """
        Update call status.
        
        Args:
            call_id: Call ID
            status: New status
            resolution: Resolution notes
            resolved_by: User resolving the call (default: assigned agent)
            
        Returns:
            Updated Call object
        """
        call = Call.query.get_or_404(call_id)
        status = security.validate_status(status)
        
        if resolution:
            resolution = security.sanitize_input(resolution, 5000)
        
        call.status = status
        if resolution:
            call.resolution = resolution
        
        if status == 'Resolved' and not call.resolved_at:
            call.resolved_at = datetime.now(timezone.utc)
            call.resolved_by = resolved_by or call.assigned_to
        elif status != 'Resolved':
            # Reopened: the previous resolution data no longer applies
            call.resolved_at = None
            call.resolved_by = None
        
        CallService._commit()
        return call
    
    @staticmethod
    def log_interaction(sender_id: str, question: str, answer: str,
                       category: str = "General", full_name: str = None,
                       phone: str = None) -> bool:
        """
        Log a client interaction.
        
        Args:
            sender_id: WhatsApp sender ID
            question: User's question
            answer: Bot's answer
            category: Interaction category
            full_name: Client's name
            phone: Client's phone
            
        Returns:
            True if successful
        """
        sender_id = security.sanitize_sender_id(sender_id)
        question = security.sanitize_input(question, 5000)
        answer = security.sanitize_input(answer, 5000)
        category = security.sanitize_input(category, 100)
        
        interaction = ClientInteraction(
            sender_id=sender_id,
            full_name=full_name,
            phone=phone,
            question=question,
            answer=answer,
            category=category,
            timestamp=datetime.now(timezone.utc)
        )
        
        db.session.add(interaction)
        try:
            db.session.commit()
            return True
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error logging interaction: {e}")
            return False
    
    @staticmethod
    def log_to_json(sender_id: str, question: str, answer: str,
                   category: str = "General") -> bool:
        """
        Log interaction to JSON file.
        
        Args:
            sender_id: WhatsApp sender ID
            question: User's question
            answer: Bot's answer
            category: Interaction category
            
        Returns:
            True if successful
        """
        log_file = config.LOG_FILE
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "sender_id": sender_id[:50],
            "question": question[:500],
            "answer": answer[:500],
            "category": category
        }
        
        try:
            with _json_log_lock:
                logs = CallService._read_json_log(log_file)
                logs.append(entry)
                
                # Write aside and swap, so a crash cannot truncate the log
                tmp_file = f"{log_file}.tmp"
                with open(tmp_file, 'w', encoding='utf-8') as f:
                    json.dump(logs, f, indent=4, ensure_ascii=True)
                os.replace(tmp_file, log_file)
            
            return True
        except Exception as e:
            logger.error(f"Error logging to JSON: {e}")
            return False
    
    @staticmethod
    def _read_json_log(log_file: str) -> list:
        """Read the JSON log, setting a corrupt file aside instead of failing."""
        if not os.path.exists(log_file):
            return []
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                logs = json.load(f)
            if isinstance(logs, list):
                return logs
        except ValueError:
            pass
        backup = f"{log_file}.corrupt-{datetime.now():%Y%m%d%H%M%S}"
        os.replace(log_file, backup)
        logger.error("JSON log was corrupt, moved to %s", backup)
        return []
    
    @staticmethod
    def get_calls_for_user(user_id: int = None, status: str = None,
                          search: str = None, page: int = 1, 
                          per_page: int = 20) -> dict:
        """
        Get calls with filters and pagination.
        
        Args:
            user_id: Filter by assigned user
            status: Filter by status
            search: Search term
            page: Page number
            per_page: Items per page
            
        Returns:
            Dictionary with calls and pagination data
        """
        query = Call.query
        
        if user_id:
            query = query.filter_by(assigned_to=user_id)
        
        if status and status != 'all':
            query = query.filter_by(status=status.title())
        
        if search:
            search_pattern = f'%{search.lower()}%'
            from sqlalchemy import or_
            query = query.filter(or_(
                Call.full_name.ilike(search_pattern),
                Call.sender_id.ilike(search_pattern),
                Call.phone.ilike(search_pattern)
            ))
        
        pagination = query.order_by(Call.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        
        return {
            'calls': pagination.items,
            'page': pagination.page,
            'total_pages': pagination.pages,
            'total_items': pagination.total
        }


# Singleton instance
call_service = CallService()
