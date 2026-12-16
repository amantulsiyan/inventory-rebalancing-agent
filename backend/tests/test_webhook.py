"""Telegram webhook route and startup registration, with Telegram itself faked out."""
import pytest
from fastapi.testclient import TestClient

import bot
import main

URL = "/api/telegram/webhook"
SECRET = "s3cret+/with=base64chars"  # like a Render generated value: not valid as a Telegram token as is
UPD = {"update_id": 1, "message": {"message_id": 1, "chat": {"id": 42}, "text": "/flags critical"}}


@pytest.fixture
def sent(monkeypatch):
    """Capture every Telegram API call instead of sending it."""
    calls = []
    monkeypatch.setattr(bot, "tg", lambda client, method, **p: calls.append((method, p)) or {"ok": True})
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:fake")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", SECRET)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    return calls


def post(client, body=UPD, token=None, **kw):
    headers = {} if token is None else {"X-Telegram-Bot-Api-Secret-Token": token}
    return client.post(URL, json=body, headers=headers, **kw)


def test_good_secret_replies_to_the_chat(sent):
    with TestClient(main.app) as c:
        r = post(c, token=bot.webhook_token(SECRET))
    assert r.status_code == 200 and r.json() == {"ok": True}
    msgs = [p for m, p in sent if m == "sendMessage"]
    assert msgs and msgs[0]["chat_id"] == 42 and "Fruit Juice 1L" in msgs[0]["text"]


def test_callback_button_works(sent):
    upd = {"update_id": 2, "callback_query": {"id": "cb", "data": "transfers", "message": {"chat": {"id": 7}}}}
    with TestClient(main.app) as c:
        assert post(c, body=upd, token=bot.webhook_token(SECRET)).status_code == 200
    assert ("answerCallbackQuery", {"callback_query_id": "cb"}) in sent
    assert any(m == "sendMessage" and p["chat_id"] == 7 and "Transfers for" in p["text"] for m, p in sent)


@pytest.mark.parametrize("token", [None, "", "wrong", SECRET])  # the raw secret is not what Telegram sends
def test_wrong_or_missing_secret_is_refused(sent, token):
    with TestClient(main.app) as c:
        assert post(c, token=token).status_code == 403
    assert not sent


def test_bad_bodies_are_refused(sent):
    with TestClient(main.app) as c:
        tok = {"X-Telegram-Bot-Api-Secret-Token": bot.webhook_token(SECRET)}
        assert c.post(URL, content=b"not json", headers=tok).status_code == 400
        assert c.post(URL, json=[1, 2], headers=tok).status_code == 400
        assert c.post(URL, json={"update_id": 3}, headers=tok).status_code == 200  # nothing to answer
    assert not [m for m, _ in sent if m == "sendMessage"]


@pytest.mark.parametrize("unset", ["TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET"])
def test_route_hidden_when_bot_not_configured(sent, monkeypatch, unset):
    monkeypatch.delenv(unset)
    with TestClient(main.app) as c:
        assert post(c, token=bot.webhook_token(SECRET)).status_code == 404


def test_webhook_token_is_telegram_safe():
    t = bot.webhook_token(SECRET)
    assert t != SECRET and len(t) == 64 and all(ch in "0123456789abcdef" for ch in t)


def test_startup_registers_webhook_on_render(sent, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://inventory-agent-api.onrender.com/")
    with TestClient(main.app):
        import time
        for _ in range(50):  # registration runs on a background thread
            if any(m == "setWebhook" for m, _ in sent):
                break
            time.sleep(0.05)
    hook = next(p for m, p in sent if m == "setWebhook")
    assert hook["url"] == "https://inventory-agent-api.onrender.com/api/telegram/webhook"
    assert hook["secret_token"] == bot.webhook_token(SECRET)
    assert any(m == "setMyCommands" for m, _ in sent)


def test_startup_does_not_register_locally(sent):
    with TestClient(main.app):
        pass
    assert not any(m == "setWebhook" for m, _ in sent)
