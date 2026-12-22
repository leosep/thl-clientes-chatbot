"""
Authentication routes for The Highlight Chatbot admin panel.
"""

from flask import Blueprint, render_template, redirect, url_for, request, session, flash, g
from functools import wraps
from database.models import User
from services.rate_limiter import RateLimiter
from services.session_service import session_service
from config import config
from config.security import security

auth_bp = Blueprint('auth', __name__)

# Kept on the server: a counter in the cookie resets by deleting the cookie
login_limiter = RateLimiter(config.MAX_LOGIN_ATTEMPTS, config.LOGIN_WINDOW_SECONDS)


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
        
        # The user may have been deleted or had their role changed since login
        g.current_user = User.query.filter_by(username=session.get('username')).first()
        if not g.current_user:
            session.clear()
            return redirect(url_for('auth.login'))
        session['role'] = g.current_user.role
        
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """Decorator to require admin role."""
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if not g.current_user.is_admin():
            flash('Access denied', 'error')
            return redirect(url_for('auth.dashboard'))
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
        attempt_key = (request.remote_addr, username.lower())
        if not login_limiter.is_allowed(attempt_key):
            flash('Too many failed attempts. Please try again later.', 'error')
            return render_template('login.html'), 429
        
        user = session_service.authenticate_user(username, password)
        
        if user:
            login_limiter.reset(attempt_key)
            session.clear()
            session['logged_in'] = True
            session['username'] = user.username
            session['role'] = user.role
            session['client_ip'] = request.remote_addr
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('auth.dashboard'))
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
    return redirect(url_for('auth.dashboard'))


@auth_bp.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard."""
    return render_template('dashboard.html', username=session['username'])
