"""
Authentication routes for The Highlight Chatbot admin panel.
"""

from flask import Blueprint, render_template, redirect, url_for, request, session, flash
from functools import wraps
from datetime import timedelta
from database import db
from database.models import User
from services.session_service import session_service
from config import config
from config.security import security

auth_bp = Blueprint('auth', __name__)


def login_required(f):
    """Decorator to require login."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for('auth.login'))
        
        # Check session IP
        if 'client_ip' not in session:
            session['client_ip'] = request.remote_addr
        elif session['client_ip'] != request.remote_addr:
            session.clear()
            flash('Session invalidated due to IP change', 'error')
            return redirect(url_for('auth.login'))
        
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """Decorator to require admin role."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in') or session.get('role') != 'admin':
            flash('Access denied', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Login route."""
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        
        # Sanitize username
        username = security.sanitize_username(username)
        
        # Check login attempts
        if 'login_attempts' not in session:
            session['login_attempts'] = 0
        session['login_attempts'] += 1
        
        if session['login_attempts'] > config.MAX_LOGIN_ATTEMPTS:
            flash('Too many failed attempts. Please try again later.', 'error')
            return render_template('login.html')
        
        user = session_service.authenticate_user(username, password)
        
        if user:
            session.clear()
            session['logged_in'] = True
            session['username'] = user.username
            session['role'] = user.role
            session['client_ip'] = request.remote_addr
            session['login_attempts'] = 0
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials', 'error')
    
    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    """Logout route."""
    username = session.get('username', 'User')
    session.clear()
    flash(f'Goodbye, {username}!', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/')
@login_required
def index():
    """Dashboard redirect."""
    return redirect(url_for('dashboard'))


@auth_bp.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard."""
    return render_template('dashboard.html', username=session['username'])
