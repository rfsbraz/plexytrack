"""Login wall keeps the original URL and lets OAuth callbacks through."""

import json
import os
import time
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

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


def _login(client, login_url="/login"):
    return client.post(
        login_url, data={"username": USERNAME, "password": PASSWORD}
    )


def _location(resp):
    parts = urlsplit(resp.headers["Location"])
    return parts


@pytest.mark.parametrize("path", ["/oauth/simkl", "/oauth/trakt"])
def test_oauth_callback_keeps_code_when_logged_out(client, monkeypatch, path):
    seen = []

    def fake_simkl(code):
        seen.append(("simkl", code))
        return {"access_token": "simkl-token"}

    def fake_trakt(code):
        seen.append(("trakt", code))
        return {"access_token": "trakt-token"}

    monkeypatch.setattr(app_module, "exchange_code_for_simkl_tokens", fake_simkl)
    monkeypatch.setattr(app_module, "exchange_code_for_tokens", fake_trakt)
    monkeypatch.setattr(app_module, "save_provider", lambda *a, **k: None)

    service = path.rsplit("/", 1)[1]
    # The callback needs the state from an authorize step started in this session.
    client.post("/login", data={"username": USERNAME, "password": PASSWORD})
    with client.session_transaction() as sess:
        sess["oauth_states"] = {
            service: {"state": "xyz", "created": time.time()}
        }
        sess.pop("authenticated", None)

    resp = client.get(path + "?code=abc123&state=xyz")

    assert seen == [(service, "abc123")]
    location = resp.headers.get("Location", "")
    assert urlsplit(location).path != "/login"


def test_login_redirect_keeps_next_and_returns_there(client):
    original = "/settings?tab=simkl&view=all"
    resp = client.get(original)
    assert resp.status_code == 302
    loc = _location(resp)
    assert loc.path == "/login"
    next_values = parse_qs(loc.query).get("next")
    assert next_values == [original]

    login_url = loc.path + "?" + loc.query
    page = client.get(login_url)
    assert page.status_code == 200

    posted = _login(client, login_url)
    assert posted.status_code == 302
    dest = _location(posted)
    assert dest.path + "?" + dest.query == original
    with client.session_transaction() as sess:
        assert sess.get("authenticated") is True


def test_next_survives_login_post_without_query(client):
    original = "/settings?tab=simkl&view=all"
    page = client.get("/login?" + urlencode({"next": original}))
    assert 'name="next" value="/settings?tab=simkl&amp;view=all"' in page.get_data(as_text=True)
    posted = client.post(
        "/login",
        data={"username": USERNAME, "password": PASSWORD, "next": original},
    )
    assert posted.status_code == 302
    dest = _location(posted)
    assert dest.path + "?" + dest.query == original


def test_next_keeps_question_mark_inside_query_value(client):
    original = "/backup?message=Continue?"
    resp = client.get(original)
    assert resp.status_code == 302
    loc = _location(resp)
    assert loc.path == "/login"
    assert parse_qs(loc.query).get("next") == [original]


def test_login_without_next_goes_to_index(client):
    posted = _login(client)
    assert posted.status_code == 302
    assert _location(posted).path == "/"


@pytest.mark.parametrize("bad", [
    "https://evil.example/phish",
    "//evil.example/phish",
    "/\\evil.example",
    "\\\\evil.example",
    "evil.example",
    "javascript:alert(1)",
    "/\t/evil.example",
])
def test_offsite_next_is_rejected(client, bad):
    posted = _login(client, "/login?" + urlencode({"next": bad}))
    assert posted.status_code == 302
    dest = _location(posted)
    assert dest.netloc == ""
    assert "evil.example" not in posted.headers["Location"]
    assert dest.path == "/"
