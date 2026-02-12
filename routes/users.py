"""
User management routes for The Highlight Chatbot admin panel.
"""

from flask import Blueprint, render_template, redirect, url_for, request, session, flash
from database import db
from database.models import User
from services.session_service import session_service
from config.security import security
from config import config

users_bp = Blueprint('users', __name__)


@users_bp.route('/users')
def user_manager():
    """User management page (admin only)."""
    if not session.get('logged_in'):
        return redirect(url_for('auth.login'))
    
    user = User.query.filter_by(username=session['username']).first()
    if not user or user.role != 'admin':
        flash('Access denied', 'error')
        return redirect(url_for('dashboard'))
    
    users = User.query.all()
    return render_template('user_manager.html', users=users)


@users_bp.route('/users/add', methods=['GET', 'POST'])
def add_user():
    """Add new user page."""
    if not session.get('logged_in'):
        return redirect(url_for('auth.login'))
    
    current_user = User.query.filter_by(username=session['username']).first()
    if current_user.role != 'admin':
        flash('Access denied', 'error')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        province = request.form.get('province', '')
        location = request.form.get('location', '')
        role = request.form.get('role', 'limited')
        
        # Sanitize inputs
        username = security.sanitize_username(username)
        role = security.validate_role(role)
        
        # Check if username exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'error')
            return render_template('add_user.html', error='Username already exists')
        
        # Check password strength
        is_strong, message = security.check_password_strength(password)
        if not is_strong:
            flash(message, 'error')
            return render_template('add_user.html', error=message)
        
        # Create user
        session_service.create_user(
            username=username,
            password=password,
            role=role,
            province=province if province else None,
            location=location if location else None
        )
        
        flash(f'User {username} created successfully', 'success')
        return redirect(url_for('users.user_manager'))
    
    return render_template('add_user.html', provinces=config.PROVINCES, locations=config.PROVINCES)


@users_bp.route('/users/edit/<int:user_id>', methods=['GET', 'POST'])
def edit_user(user_id):
    """Edit user page."""
    if not session.get('logged_in'):
        return redirect(url_for('auth.login'))
    
    current_user = User.query.filter_by(username=session['username']).first()
    if current_user.role != 'admin':
        flash('Access denied', 'error')
        return redirect(url_for('dashboard'))
    
    user = User.query.get_or_404(user_id)
    
    if request.method == 'POST':
        user.province = request.form.get('province', '') or None
        user.location = request.form.get('location', '') or None
        role = request.form.get('role', 'limited')
        user.role = security.validate_role(role)
        
        db.session.commit()
        flash(f'User {user.username} updated successfully', 'success')
        return redirect(url_for('users.user_manager'))
    
    return render_template('edit_user.html', user=user, provinces=config.PROVINCES, locations=config.PROVINCES)


@users_bp.route('/users/delete/<int:user_id>', methods=['POST'])
def delete_user(user_id):
    """Delete user."""
    if not session.get('logged_in'):
        return redirect(url_for('auth.login'))
    
    current_user = User.query.filter_by(username=session['username']).first()
    if current_user.role != 'admin':
        flash('Access denied', 'error')
        return redirect(url_for('dashboard'))
    
    user_to_delete = User.query.get_or_404(user_id)
    
    # Prevent self-deletion
    if user_to_delete.username == session['username']:
        flash('You cannot delete yourself', 'error')
        return redirect(url_for('users.user_manager'))
    
    username = user_to_delete.username
    db.session.delete(user_to_delete)
    db.session.commit()
    
    flash(f'User {username} deleted successfully', 'success')
    return redirect(url_for('users.user_manager'))
