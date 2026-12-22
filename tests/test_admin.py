import pytest

import admin
from database.models import Call, User
from routes.auth import login_limiter
from services.call_service import call_service


@pytest.fixture
def login(database):
    login_limiter.requests.clear()

    def _login(username, password):
        client = admin.app.test_client()
        response = client.post('/login', data={'username': username, 'password': password})
        assert response.status_code == 302
        return client
    return _login


@pytest.fixture
def boss(login):
    return login('admin1', 'admin-pass')


@pytest.fixture
def call(database):
    return call_service.schedule_call('1809', "Ana <b>O'Brien</b>", '1809', 'ya').id


def test_all_admin_pages_render(boss, call):
    for url in ('/dashboard', '/calls', f'/calls/{call}', '/users', '/users/add', '/users/edit/2',
                '/logs?q=ana', '/dashboard/stats', '/whatsapp_link'):
        assert boss.get(url).status_code == 200, url
    page = boss.get('/calls').text
    assert '<b>O' not in page and '&lt;b&gt;O&#39;Brien' in page
    assert boss.get('/nope').status_code == 404


def test_anonymous_and_agent_are_kept_out(login, call):
    anonymous, agent = admin.app.test_client(), login('agent1', 'agent-pass')
    for url in ('/users', '/logs', '/dashboard/stats', '/whatsapp_link'):
        assert anonymous.get(url).headers['Location'] == '/login'
        assert agent.get(url).headers['Location'] == '/dashboard'
    assert agent.get('/calls').status_code == 200


def test_login_limit_survives_cookie_removal(login):
    for expected in [200] * 5 + [429]:
        response = admin.app.test_client().post('/login', data={'username': 'admin1', 'password': 'x'})
        assert response.status_code == expected


def test_call_lifecycle(boss, call, database):
    def update(**data):
        boss.post(f'/calls/update/{call}', data=data)
        database.session.expire_all()
        return database.session.get(Call, call)
    updated = update(status='Resolved', resolution='listo')
    assert updated.resolved_user.username == 'admin1' and updated.assigned_user.username == 'agent1'
    assert update(status='Bogus').status == 'Resolved'
    assert update(status='Pending').resolved_at is None
    assert update(status='Pending', assigned_to='').assigned_to is None
    assert update(status='In Progress', assigned_to='2').assigned_to == 2
    assert 'Ana' in boss.get('/calls?status=In+Progress').text


def test_user_management(boss, login, call, database):
    boss.post('/users/add', data={'username': 'nuevo', 'password': 'larga-123', 'role': 'limited'})
    assert User.query.filter_by(username='nuevo').count() == 1
    boss.post('/users/edit/1', data={'role': 'limited'})
    database.session.expire_all()
    assert database.session.get(User, 1).role == 'admin'

    agent = login('agent1', 'agent-pass')
    boss.post('/users/delete/2')
    assert agent.get('/calls').headers['Location'] == '/login'
    database.session.expire_all()
    assert database.session.get(Call, call).assigned_to is None


def test_stats(boss, call):
    assert boss.get('/api/stats?filter=daily').json['total_calls'] == 1
    assert boss.get('/api/stats?filter=custom&start_date=2020-01-01&end_date=2020-01-02').json['total_calls'] == 0
    assert boss.get('/api/stats?filter=custom').status_code == 400


def test_api_rejects_bad_json(database):
    client = admin.app.test_client()
    assert client.post('/api/schedule_client_call', data='[]', content_type='application/json').status_code == 400


def test_no_default_passwords(database, monkeypatch):
    monkeypatch.delenv('ADMIN_PASSWORD')
    User.query.delete()
    database.session.commit()
    admin.init_database(admin.app)
    assert [u.username for u in User.query.all()] == ['agent1']
