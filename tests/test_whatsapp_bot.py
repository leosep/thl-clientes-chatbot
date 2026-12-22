import hashlib
import hmac
import json
import threading
import time

import pytest
import requests
from flask import Flask

import whatsapp_bot
from whatsapp_bot import OrderedWorkers, WhatsAppBot, split_message


class FakeResponse:
    def __init__(self, status=200, body=None):
        self.status_code, self.ok, self.text = status, status < 400, ''
        self._body = body or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if not self.ok:
            raise requests.exceptions.HTTPError(str(self.status_code))


@pytest.fixture
def bot(monkeypatch):
    app = Flask(__name__)
    bot = WhatsAppBot(app)
    bot.client = app.test_client()
    bot.asked, bot.sent = [], []

    def ask(question, sender):
        bot.asked.append((sender, question))
        return f'eco {question}'
    monkeypatch.setattr(bot, '_ask_backend', ask)
    monkeypatch.setattr(bot.whatsapp, 'send_message', lambda to, text: bot.sent.append((to, text)))
    return bot


def drain(bot):
    for worker in bot.workers._workers:
        worker.shutdown(wait=True)


def post(bot, *messages, secret=b'secret'):
    body = json.dumps({'object': 'whatsapp_business_account', 'entry': [
        {'changes': [{'field': 'messages', 'value': {'messages': list(messages)}}]}
    ]}).encode()
    signature = 'sha256=' + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return bot.client.post('/webhook', data=body, content_type='application/json',
                           headers={'X-Hub-Signature-256': signature})


def text(id, body='hola', sender='18095551234'):
    return {'id': id, 'from': sender, 'type': 'text', 'text': {'body': body}}


def test_message_is_answered_once(bot):
    assert post(bot, text('a')).status_code == 200
    assert post(bot, text('a')).status_code == 200  # Meta redelivery
    drain(bot)
    assert bot.sent == [('18095551234', 'eco hola')]


def test_bad_signature_is_rejected(bot):
    assert post(bot, text('a'), secret=b'other').status_code == 403
    assert bot.client.post('/webhook', json={}).status_code == 403
    drain(bot)
    assert bot.sent == []


def test_webhook_does_not_wait_for_the_backend(bot, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(bot, '_ask_backend', lambda q, s: release.wait(10) and 'ok')
    start = time.monotonic()
    assert post(bot, text('a')).status_code == 200
    assert time.monotonic() - start < 2
    release.set()
    drain(bot)
    assert bot.sent == [('18095551234', 'ok')]


def test_rate_limit_is_per_sender(bot):
    bot.rate_limiter.max_requests = 2
    post(bot, *[text(str(i)) for i in range(4)], text('x', sender='1829'))
    drain(bot)
    assert sorted(to for to, _ in bot.sent) == ['18095551234', '18095551234', '1829']


def test_media_and_reactions(bot):
    post(bot, {'id': 'a', 'from': '1809', 'type': 'audio'}, {'id': 'b', 'from': '1809', 'type': 'reaction'})
    drain(bot)
    assert len(bot.sent) == 1 and 'solo puedo leer mensajes de texto' in bot.sent[0][1]


def test_backend_failure_gives_friendly_answer(bot, monkeypatch):
    def fail(*args):
        raise requests.exceptions.ConnectionError()
    monkeypatch.setattr(bot, '_ask_backend', fail)
    post(bot, text('a'))
    drain(bot)
    assert bot.sent[0][1] == bot.ERROR_MESSAGE


def test_messages_of_a_sender_keep_their_order():
    workers, done = OrderedWorkers(4), []
    futures = [workers.submit('ana', lambda i=i: (time.sleep(0.01 * (5 - i)), done.append(i))) for i in range(5)]
    for future in futures:
        future.result(5)
    assert done == list(range(5))


def test_web_user_cannot_pose_as_whatsapp_client(bot):
    ok = bot.client.post('/ask', json={'question': 'hola', 'sender': '18095551234'})
    assert ok.status_code == 200
    assert bot.asked == [('web_18095551234', 'hola')]
    for body in ({'question': 5, 'sender': 'a'}, {'question': 'x'}, []):
        assert bot.client.post('/ask', json=body).status_code == 400


def test_verify_webhook(bot):
    url = '/webhook?hub.mode=subscribe&hub.challenge=123&hub.verify_token='
    assert bot.client.get(url + 'verify').data == b'123'
    assert bot.client.get(url + 'bad').status_code == 403


@pytest.mark.parametrize('statuses,attempts,ok', [
    ([500, 429, 200], 3, True), ([400], 1, False), ([500, 500, 500], 3, False),
])
def test_send_retries_only_transient_errors(monkeypatch, statuses, attempts, ok):
    pending, count = list(statuses), []
    monkeypatch.setattr(whatsapp_bot.time, 'sleep', lambda s: None)
    monkeypatch.setattr(whatsapp_bot.requests, 'post',
                        lambda *a, **k: count.append(1) or FakeResponse(pending.pop(0)))
    service = whatsapp_bot.WhatsAppService()
    if ok:
        service.send_message('1', 'x')
    else:
        with pytest.raises(requests.exceptions.HTTPError):
            service.send_message('1', 'x')
    assert len(count) == attempts


def test_split_message():
    message = 'palabra ' * 1000
    parts = split_message(message, 4096)
    assert all(len(p) <= 4096 for p in parts)
    assert ' '.join(parts) == message.strip()
    assert split_message('x' * 10, 4) == ['xxxx', 'xxxx', 'xx']
