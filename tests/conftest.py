"""Test setup: temporary SQLite database, fake credentials and no network."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Must be set before importing the apps; they take precedence over .env
_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(
    DATABASE_URL='sqlite:///' + (Path(_tmp.name) / 'test.db').as_posix(),
    LOG_FILE=str(Path(_tmp.name) / 'log.json'),
    SECRET_KEY='test', BACKEND_SECRET_KEY='test', HTTPS_ENABLED='false',
    OPENAI_API_KEY='test', WHATSAPP_ACCESS_TOKEN='test',
    WHATSAPP_PHONE_NUMBER_ID='1', WHATSAPP_VERIFY_TOKEN='verify',
    WHATSAPP_APP_SECRET='secret', ADMIN_PASSWORD='admin-pass',
    AGENT_PASSWORD='agent-pass', TRUSTED_PROXIES='0', MAX_LOGIN_ATTEMPTS='5'
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Tests must not use the network')
    monkeypatch.setattr('requests.sessions.Session.request', blocked)


@pytest.fixture
def database():
    """Empty tables, plus the default users."""
    import admin
    from database import db
    with admin.app.app_context():
        db.drop_all()
    admin.init_database(admin.app)
    with admin.app.app_context():
        yield db
        db.session.remove()
