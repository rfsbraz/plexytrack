"""OAuth callbacks opened without login must carry the state from the authorize step."""

import json
import os
import sys
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from werkzeug.security import generate_password_hash

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module

USERNAME = "owner"
PASSWORD = "correct-horse-battery"


@pytest.fixture
def client(tmp_path, monkeypatch):
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text(json.dumps({
        "username": USERNAME,
        "password_hash": generate_password_hash(
            PASSWORD, method="pbkdf2:sha256", salt_length=16
        ),
        "is_default": False,
        "pw_ack": True,
    }))
    monkeypatch.setattr(app_module, "CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(app_module, "CREDENTIALS_FILE", str(creds_file))
    app_module._login_attempts.clear()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@pytest.fixture
def exchanged(monkeypatch):
    calls = []

    def fake_simkl(code):
        calls.append(("simkl", code))
        return {"access_token": "simkl-token"}

    def fake_trakt(code):
        calls.append(("trakt", code))
        return {"access_token": "trakt-token"}

    monkeypatch.setattr(app_module, "exchange_code_for_simkl_tokens", fake_simkl)
    monkeypatch.setattr(app_module, "exchange_code_for_tokens", fake_trakt)
    monkeypatch.setattr(app_module, "save_provider", lambda *a, **k: None)
    return calls


def _login(client):
    resp = client.post("/login", data={"username": USERNAME, "password": PASSWORD})
    assert resp.status_code == 302


def _start_authorize(client, service="simkl"):
    """Log in, open the authorize page and return the state on the provider link."""
    _login(client)
    page = client.get(f"/authorize/{service}")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    marker = 'href="'
    start = html.index('class="button primary auth-link"')
    href_start = html.rindex(marker, 0, start) + len(marker)
    href = html[href_start:html.index('"', href_start)].replace("&amp;", "&")
    states = parse_qs(urlsplit(href).query).get("state")
    return states[0] if states else None


def _log_out_of_app(client):
    with client.session_transaction() as sess:
        sess.pop("authenticated", None)


def _stored_states(client):
    with client.session_transaction() as sess:
        return dict(sess.get("oauth_states") or {})


def test_authorize_url_carries_random_state(client):
    first = _start_authorize(client)
    second = _start_authorize(client)
    assert first and second
    assert first != second
    stored = _stored_states(client)
    assert stored["simkl"]["state"] == second


def test_valid_state_works_when_login_is_enabled(client, exchanged):
    state = _start_authorize(client)
    _log_out_of_app(client)
    resp = client.get("/oauth/simkl", query_string={"code": "abc123", "state": state})
    assert resp.status_code == 302
    assert urlsplit(resp.headers["Location"]).path == "/config"
    assert exchanged == [("simkl", "abc123")]


def test_missing_state_is_rejected(client, exchanged):
    _start_authorize(client)
    _log_out_of_app(client)
    resp = client.get("/oauth/simkl?code=abc123")
    assert resp.status_code == 400
    assert exchanged == []
    assert "state" in resp.get_data(as_text=True).lower()


def test_callback_without_started_authorize_is_rejected(client, exchanged):
    resp = client.get("/oauth/simkl?code=abc123&state=whatever")
    assert resp.status_code == 400
    assert exchanged == []


def test_wrong_state_is_rejected(client, exchanged):
    _start_authorize(client)
    _log_out_of_app(client)
    resp = client.get("/oauth/simkl?code=abc123&state=not-the-right-state")
    assert resp.status_code == 400
    assert exchanged == []


def test_expired_state_is_rejected(client, exchanged):
    state = _start_authorize(client)
    with client.session_transaction() as sess:
        states = dict(sess["oauth_states"])
        states["simkl"] = dict(states["simkl"], created=time.time() - 11 * 60)
        sess["oauth_states"] = states
    _log_out_of_app(client)
    resp = client.get("/oauth/simkl", query_string={"code": "abc123", "state": state})
    assert resp.status_code == 400
    assert exchanged == []


def test_reused_state_is_rejected(client, exchanged):
    state = _start_authorize(client)
    _log_out_of_app(client)
    first = client.get("/oauth/simkl", query_string={"code": "abc123", "state": state})
    assert first.status_code == 302
    second = client.get("/oauth/simkl", query_string={"code": "abc123", "state": state})
    assert second.status_code == 400
    assert exchanged == [("simkl", "abc123")]


def test_non_ascii_state_is_rejected_without_500(client, exchanged):
    _start_authorize(client)
    _log_out_of_app(client)
    resp = client.get("/oauth/simkl", query_string={"code": "abc123", "state": "\u00e9tat-\u2603"})
    assert resp.status_code == 400
    assert exchanged == []


def test_state_for_one_service_does_not_pass_for_another(client, exchanged):
    state = _start_authorize(client, "simkl")
    _log_out_of_app(client)
    resp = client.get("/oauth/trakt", query_string={"code": "abc123", "state": state})
    assert resp.status_code == 400
    assert exchanged == []


@pytest.mark.parametrize("service", ["simkl", "trakt"])
def test_legacy_callback_with_valid_state_works_when_logged_out(client, exchanged, service):
    state = _start_authorize(client, service)
    _log_out_of_app(client)
    resp = client.get(f"/{service}", query_string={"code": "abc123", "state": state})
    if resp.status_code == 302 and urlsplit(resp.headers["Location"]).path == f"/oauth/{service}":
        resp = client.get(resp.headers["Location"])
    assert resp.status_code == 302
    assert urlsplit(resp.headers["Location"]).path == "/config"
    assert exchanged == [(service, "abc123")]


def test_legacy_simkl_callback_without_state_is_rejected(client, exchanged):
    _start_authorize(client)
    _log_out_of_app(client)
    resp = client.get("/simkl?code=abc123")
    if resp.status_code == 302 and urlsplit(resp.headers["Location"]).path == "/oauth/simkl":
        resp = client.get(resp.headers["Location"])
    assert resp.status_code == 400
    assert exchanged == []
