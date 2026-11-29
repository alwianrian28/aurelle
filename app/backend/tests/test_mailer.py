"""Email through Resend: what is sent, to whom, and that a failure never breaks the request."""
import requests

from test_api import api  # noqa: F401  (the shared app fixture)


class _Reply:
    def __init__(self, status_code=200, text='{"id": "x"}'):
        self.status_code, self.text = status_code, text


def _capture(monkeypatch, reply=None, error=None):
    sent = []

    def post(payload, key):
        sent.append((payload, key))
        if error:
            raise error
        return reply or _Reply()

    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setattr("app.mailer._post", post)
    return sent


def test_nothing_is_sent_without_a_key(api):
    from app import mailer

    assert not mailer.enabled() and mailer.send("a@example.com", "Hi", ["x"]) is False
    r = api.post("/api/auth/register", json={"email": "a@example.com", "username": "Tester", "password": "password123"})
    assert "devToken" in r.json()  # development fallback is unchanged


def test_account_links_are_emailed_and_not_echoed(api, monkeypatch):
    sent = _capture(monkeypatch)
    monkeypatch.setenv("MAIL_REPLY_TO", "store@example.com")
    r = api.post("/api/auth/register", json={"email": "a@example.com", "username": "Tester", "password": "password123"})
    assert r.status_code == 201 and "devToken" not in r.json()
    payload, key = sent[0]
    assert key == "re_test_key" and payload["to"] == ["a@example.com"] and payload["reply_to"] == "store@example.com"
    assert payload["from"] == "Aurelle <onboarding@resend.dev>" and "/auth/verify-email?token=" in payload["text"]
    token = payload["text"].rsplit("token=", 1)[1].strip()
    assert api.post("/api/auth/verify", json={"token": token}).json() == {"result": "ok"}  # the emailed link works

    assert "devToken" not in api.post("/api/auth/forgot", json={"email": "a@example.com"}).json()
    assert "/auth/reset-password?token=" in sent[1][0]["text"]
    before = len(sent)
    assert api.post("/api/auth/forgot", json={"email": "nobody@example.com"}).json() == {"ok": True}
    assert len(sent) == before  # unknown address: same answer, no email


def test_newsletter_welcome_goes_out_once_in_the_readers_language(api, monkeypatch):
    sent = _capture(monkeypatch)
    form = {"email": "reader@example.com", "consent": True, "consentVersion": "v1", "locale": "id", "source": "footer"}
    assert api.post("/api/newsletter", json=form).json() == {"status": "subscribed"}
    assert api.post("/api/newsletter", json=form).json() == {"status": "subscribed"}  # same answer
    assert len(sent) == 1 and sent[0][0]["to"] == ["reader@example.com"] and "newsletter Aurelle" in sent[0][0]["subject"]
    api.post("/api/newsletter", json={**form, "email": "ja@example.com", "locale": "ja"})
    assert sent[1][0]["subject"] == "You are on the Aurelle list"  # no Japanese wording yet: English


def test_a_failed_send_does_not_lose_the_signup_or_break_the_form(api, monkeypatch):
    form = {"email": "reader@example.com", "consent": True, "consentVersion": "v1", "locale": "en", "source": "footer"}
    _capture(monkeypatch, error=requests.ConnectionError("down"))
    assert api.post("/api/newsletter", json=form).json() == {"status": "subscribed"}
    _capture(monkeypatch, reply=_Reply(403, '{"message": "domain not verified"}'))
    assert api.post("/api/newsletter", json={**form, "email": "two@example.com"}).json() == {"status": "subscribed"}
    r = api.post("/api/auth/register", json={"email": "c@example.com", "username": "Tester", "password": "password123"})
    assert r.status_code == 201


def test_email_html_escapes_its_text(monkeypatch):
    from app import mailer

    sent = _capture(monkeypatch)
    assert mailer.send("a@example.com", "Hi", ["<script>alert(1)</script>"], ("Go", 'https://x.test/?a=1&b="2'))
    page = sent[0][0]["html"]
    assert "<script>" not in page and "&lt;script&gt;" in page and 'b="2' not in page
