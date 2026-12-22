import json

import pytest

import chatbot
from config import config
from database.models import Call, ClientInteraction
from services.call_service import call_service
from services.openai_service import openai_service
from services.session_service import session_service

PHONE = '18095551234'


@pytest.fixture
def ask(database, monkeypatch):
    calls = []

    def fake_openai(question, context):
        calls.append((question, context))
        return 'Respuesta IA'
    monkeypatch.setattr(openai_service, 'get_response', fake_openai)
    client = chatbot.app.test_client()

    def _ask(question, sender=PHONE, status=200):
        response = client.post('/ask', json={'question': question, 'sender': sender})
        assert response.status_code == status
        return response.json['answer']
    _ask.openai = calls
    _ask.client = client
    return _ask


def test_full_conversation(ask):
    assert '¿Cuál es tu nombre completo?' in ask('hola')
    assert "¡Gracias, Juan O'Brien!" in ask("Juan O'Brien")
    assert "¡Hola, Juan O'Brien!" in ask('Hola!')
    assert 'Respuesta IA' in ask('Hola, ¿qué servicios ofrecen?')
    question, context = ask.openai[0]
    assert 'THE HIGHLIGHT' in context
    assert ClientInteraction.query.count() == 3


def test_first_question_is_not_taken_as_name(ask):
    assert '¿Cuál es tu nombre completo?' in ask('Quiero información de bodas')
    assert 'solo tu nombre' in ask('cuánto cuesta?')
    assert '¡Gracias, Ana Pérez!' in ask('me llamo Ana Pérez')


@pytest.mark.parametrize('message,name', [
    ('Ana', 'Ana'), ('Soy José de la Cruz.', 'José de la Cruz'),
    ('María-José Núñez', 'María-José Núñez'), ('Simón Nolasco', 'Simón Nolasco'),
    ('12345', None), ('necesito un precio', None), ('ok', None), ('...', None),
    ('esto es una frase demasiado larga para ser nombre', None),
])
def test_parse_name(message, name):
    assert chatbot.parse_name(message) == name


@pytest.mark.parametrize('message,expected', [
    ('Buenas tardes', 'greeting'), ('hola aura, buenos días!', 'greeting'),
    ('hola, precio de fotos', 'openai'), ('bueno, cuéntame más', 'openai'),
    ('quiero hablar con alguien', 'schedule_call'), ('llámame', 'schedule_call'),
])
def test_context(message, expected):
    result = chatbot.get_interaction_context(message, 'Ana')
    assert ('greeting' if result.startswith('👋') else result) == expected


def test_web_users_do_not_share_session(ask):
    ask('hola', 'web_abc1')
    ask('Ana Pérez', 'web_abc1')
    assert '¿Cuál es tu nombre' in ask('hola', 'web_xyz1')


def test_schedule_call_once(ask):
    ask('soy Ana Pérez')
    assert 'agendado' in ask('quiero agendar una llamada')
    assert 'ya tenemos' in ask('quiero agendar una llamada')
    call = Call.query.one()
    assert (call.full_name, call.phone, call.assigned_user.username) == ('Ana Pérez', PHONE, 'agent1')


def test_openai_failure_gives_friendly_answer(ask, monkeypatch):
    ask('soy Ana Pérez')

    def fail(*args):
        raise RuntimeError('down')
    monkeypatch.setattr(openai_service, 'get_response', fail)
    assert 'no pude obtener' in ask('¿qué hacen?')


def test_database_failure_is_an_error_not_a_new_client(ask, monkeypatch):
    def fail(*args):
        raise RuntimeError('db down')
    monkeypatch.setattr(session_service, 'get_session', fail)
    assert 'ocurrió un error' in ask('Pedro', status=500)


@pytest.mark.parametrize('body', ['[]', '{bad', '"x"', '{}', '{"question": 5, "sender": "1"}', '{"question": "x"}'])
def test_invalid_requests(ask, body):
    response = ask.client.post('/ask', data=body, content_type='application/json')
    assert response.status_code == 400


def test_health_and_history(ask):
    ask('soy Ana Pérez')
    assert ask.client.get('/health').status_code == 200
    history = ask.client.get(f'/client_history/{PHONE}').json['history']
    assert history[0]['question'] == 'soy Ana Pérez'


def test_corrupt_json_log_is_set_aside(tmp_path, monkeypatch):
    log = tmp_path / 'log.json'
    log.write_text('[{"a": 1')
    monkeypatch.setattr(config, 'LOG_FILE', str(log), raising=False)
    assert call_service.log_to_json('1', 'q', 'a')
    assert len(json.loads(log.read_text())) == 1
    assert len(list(tmp_path.glob('*.corrupt-*'))) == 1
