"""
Call management routes for The Highlight Chatbot admin panel.
"""

from flask import Blueprint, render_template, redirect, url_for, request, session, flash
from database import db
from database.models import Call, User
from services.call_service import call_service
from routes.auth import login_required, admin_required

calls_bp = Blueprint('calls', __name__)


@calls_bp.route('/calls')
@login_required
def call_manager():
    """Call management page."""
    page = request.args.get('page', 1, type=int)
    per_page = min(100, max(1, request.args.get('per_page', 20, type=int)))
    search_query = request.args.get('q', '').lower()
    status_filter = request.args.get('status', 'all').lower()
    
    current_user = User.query.filter_by(username=session['username']).first()
    
    # Get calls for user
    if current_user.role == 'limited':
        user_id = current_user.id
    else:
        user_id = None
    
    result = call_service.get_calls_for_user(
        user_id=user_id,
        status=status_filter if status_filter != 'all' else None,
        search=search_query if search_query else None,
        page=page,
        per_page=per_page
    )
    
    # Get users for reassignment (admin only)
    users = []
    if session.get('role') == 'admin':
        users = User.query.filter_by(role='limited').all()
    
    return render_template(
        'call_manager.html',
        calls=result['calls'],
        page=result['page'],
        total_pages=result['total_pages'],
        total_items=result['total_items'],
        search_query=search_query,
        status_filter=status_filter,
        users=users
    )


@calls_bp.route('/calls/<int:call_id>')
@login_required
def call_detail(call_id):
    """Call detail page."""
    call = Call.query.get_or_404(call_id)
    current_user = User.query.filter_by(username=session['username']).first()
    
    # Check access
    if current_user.role == 'limited' and call.assigned_to != current_user.id:
        flash('Access denied', 'error')
        return redirect(url_for('calls.call_manager'))
    
    assigned_user = call.assigned_user
    resolved_user = call.resolved_user
    
    users = {}
    if current_user.role == 'admin':
        users = {u.id: u for u in User.query.filter_by(role='limited').all()}
    
    return render_template(
        'call_detail.html',
        call=call,
        assigned_user=assigned_user,
        resolved_user=resolved_user,
        users=users
    )


@calls_bp.route('/calls/update/<int:call_id>', methods=['POST'])
@login_required
def update_call(call_id):
    """Update call status."""
    call = Call.query.get_or_404(call_id)
    current_user = User.query.filter_by(username=session['username']).first()
    
    # Check access
    if current_user.role == 'limited' and call.assigned_to != current_user.id:
        flash('Access denied', 'error')
        return redirect(url_for('calls.call_manager'))
    
    new_status = request.form.get('status')
    resolution = request.form.get('resolution')
    reassign = request.form.get('reassign')
    
    # Handle reassignment (admin only)
    if reassign and current_user.role == 'admin':
        call.assigned_to = int(reassign) if reassign else None
    
    # Handle status update
    call_service.update_call_status(call_id, new_status, resolution)
    
    flash('Call updated successfully', 'success')
    
    # Preserve filters
    q = request.args.get('q', '')
    status = request.args.get('status', 'all')
    
    return redirect(url_for('calls.call_manager', q=q, status=status))
