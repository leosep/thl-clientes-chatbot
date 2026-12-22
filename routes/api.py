"""
API routes for The Highlight Chatbot.
"""

import logging
from datetime import datetime, timedelta, timezone

from flask import Blueprint, request, jsonify, session
from database.models import User, Call
from services.call_service import call_service
from config.security import security
from config import config

logger = logging.getLogger(__name__)

api_bp = Blueprint('api', __name__)


@api_bp.route('/api/schedule_client_call', methods=['POST'])
def schedule_client_call():
    """Schedule a client call from chatbot."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid JSON body'}), 400
    sender_id = data.get('sender')
    full_name = data.get('full_name')
    phone = str(data.get('phone') or '')
    preferred_time = data.get('preferred_time', 'Lo antes posible')
    
    # Validate required fields
    if not all([sender_id, full_name, phone]):
        return jsonify({'message': 'Missing required fields'}), 400
    
    # Sanitize inputs
    sender_id = security.sanitize_sender_id(sender_id)
    full_name = security.sanitize_input(full_name, 200)
    phone = security.sanitize_phone(phone)
    preferred_time = security.sanitize_input(preferred_time, 100)
    
    try:
        call_service.schedule_call(
            sender_id=sender_id,
            full_name=full_name,
            phone=phone,
            preferred_time=preferred_time
        )
        return jsonify({'message': 'Call scheduled successfully'}), 201
    except Exception as e:
        logger.exception(f"Error scheduling call: {e}")
        return jsonify({'message': 'Error scheduling call'}), 500


@api_bp.route('/api/schedule_call', methods=['POST'])
def schedule_call():
    """Schedule a call (requires authentication)."""
    if not session.get('logged_in'):
        return jsonify({'message': 'Unauthorized'}), 401
    
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid JSON body'}), 400
    sender_id = data.get('sender')
    full_name = data.get('full_name')
    phone = str(data.get('phone') or '')
    preferred_time = data.get('preferred_time', 'Lo antes posible')
    
    if not all([full_name, phone]):
        return jsonify({'message': 'Missing required fields'}), 400
    
    # Sanitize inputs
    sender_id = security.sanitize_sender_id(sender_id) if sender_id else None
    full_name = security.sanitize_input(full_name, 200)
    phone = security.sanitize_phone(phone)
    preferred_time = security.sanitize_input(preferred_time, 100)
    
    current_user = User.query.filter_by(username=session['username']).first()
    agent_id = current_user.id if current_user and current_user.role == 'limited' else None
    
    try:
        call_service.schedule_call(
            sender_id=sender_id,
            full_name=full_name,
            phone=phone,
            preferred_time=preferred_time,
            agent_id=agent_id
        )
        return jsonify({'message': 'Call scheduled successfully'}), 201
    except Exception as e:
        logger.exception(f"Error scheduling call: {e}")
        return jsonify({'message': 'Error scheduling call'}), 500


@api_bp.route('/api/stats')
def get_stats():
    """Get dashboard statistics (admin only)."""
    if not session.get('logged_in') or session.get('role') != 'admin':
        return jsonify({'message': 'Unauthorized'}), 401
    
    filter_type = request.args.get('filter', 'daily')
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    end = None
    if filter_type == 'custom':
        try:
            start = datetime.strptime(start_date_str or '', '%Y-%m-%d')
            end = datetime.strptime(end_date_str or '', '%Y-%m-%d') + timedelta(days=1)
        except ValueError:
            return jsonify({'message': 'Fechas inválidas'}), 400
    else:
        start = today - timedelta(days={'weekly': 6, 'monthly': 29}.get(filter_type, 0))
    
    # Get calls created in the period (dates are stored in UTC)
    query = Call.query.filter(Call.created_at >= start)
    if end:
        query = query.filter(Call.created_at < end)
    calls = query.all()
    
    # Count by status
    status_counts = {'Pending': 0, 'In Progress': 0, 'Resolved': 0, 'Cancelled': 0}
    for call in calls:
        if call.status in status_counts:
            status_counts[call.status] += 1
    
    # Agent stats
    agents = User.query.filter_by(role='limited').all()
    agent_stats = []
    for agent in agents:
        agent_calls = [c for c in calls if c.assigned_to == agent.id]
        resolved = [c for c in agent_calls if c.status == 'Resolved']
        agent_stats.append({
            'username': agent.username,
            'calls_assigned': len(agent_calls),
            'calls_resolved': len(resolved)
        })
    
    return jsonify({
        'call_status_data': list(status_counts.values()),
        'call_status_labels': list(status_counts.keys()),
        'total_calls': len(calls),
        'agent_stats': agent_stats,
        'locations': config.PROVINCES
    })


@api_bp.route('/api/health')
def health_check():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'service': 'the-highlight-chatbot'
    })
