"""
User management routes for The Highlight Chatbot admin panel.
"""

from flask import Blueprint, render_template, redirect, url_for, request, flash, g
from database import db
from database.models import User
from services.session_service import session_service
from config.security import security
from config import config
from routes.auth import admin_required

users_bp = Blueprint('users', __name__)


@users_bp.route('/users')
@admin_required
def user_manager():
    """User management page (admin only)."""
    users = User.query.all()
    return render_template('user_manager.html', users=users)


@users_bp.route('/users/add', methods=['GET', 'POST'])
@admin_required
def add_user():
    """Add new user page."""
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        province = request.form.get('province', '')
        location = request.form.get('location', '')
        role = request.form.get('role', 'limited')
        
        # Sanitize inputs
        username = security.sanitize_username(username)
        role = security.validate_role(role)
        
        if not username:
            flash('Username is required', 'error')
            return render_template('add_user.html', error='Username is required')
        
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
@admin_required
def edit_user(user_id):
    """Edit user page."""
    user = User.query.get_or_404(user_id)
    
    if request.method == 'POST':
        role = security.validate_role(request.form.get('role', user.role))
        if user.id == g.current_user.id and role != 'admin':
            flash('You cannot remove your own admin role', 'error')
            return redirect(url_for('users.user_manager'))
        user.role = role
        
        # Only touch what the form sends, so missing fields are not erased
        if 'province' in request.form:
            user.province = request.form['province'] or None
        if 'location' in request.form:
            user.location = request.form['location'] or None
        
        db.session.commit()
        flash(f'User {user.username} updated successfully', 'success')
        return redirect(url_for('users.user_manager'))
    
    return render_template('edit_user.html', user=user, provinces=config.PROVINCES, locations=config.PROVINCES)


@users_bp.route('/users/delete/<int:user_id>', methods=['POST'])
@admin_required
def delete_user(user_id):
    """Delete user."""
    user_to_delete = User.query.get_or_404(user_id)
    
    # Prevent self-deletion
    if user_to_delete.id == g.current_user.id:
        flash('You cannot delete yourself', 'error')
        return redirect(url_for('users.user_manager'))
    
    username = user_to_delete.username
    db.session.delete(user_to_delete)
    db.session.commit()
    
    flash(f'User {username} deleted successfully', 'success')
    return redirect(url_for('users.user_manager'))
