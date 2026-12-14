"""PlexyTrack syncs Plex with Simkl only. Trakt support was removed."""

import importlib.util
import json as jsonlib
import os
import sys
import tempfile

import requests

_TMP = tempfile.mkdtemp(prefix="plexytrack_simkl_only_")
os.environ.setdefault("PLEXYTRACK_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("PLEXYTRACK_STATE_DIR", os.path.join(_TMP, "state"))

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402
import simkl_utils  # noqa: E402


def test_trakt_modules_are_gone():
    assert importlib.util.find_spec("trakt_utils") is None
    assert importlib.util.find_spec("bridge_utils") is None
    assert importlib.util.find_spec("migration_utils") is None
    assert not [m for m in sys.modules if "trakt" in m.lower()]


class FakeSimkl:
    def __init__(self):
        self.calls = []
        self.posted_history = None

    def __call__(self, method, url, headers=None, timeout=None, params=None, json=None, **kwargs):
        path = url.replace("https://api.simkl.com", "")
        self.calls.append((method.upper(), path))
        resp = requests.Response()
        resp.url = url
        resp.status_code = 200
        payload = {}
        if path == "/sync/history" and method.upper() == "POST":
            self.posted_history = json
        elif path == "/sync/all-items":
            payload = {"movies": [], "shows": [], "anime": []}
        elif path == "/sync/activities":
            payload = {"all": "2026-01-01T00:00:00Z"}
        resp._content = jsonlib.dumps(payload).encode()
        return resp


def test_sync_runs_with_only_simkl_configured(monkeypatch):
    for name in list(os.environ):
        if name.startswith("TRAKT"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SIMKL_CLIENT_ID", "cid")
    monkeypatch.setenv("SIMKL_ACCESS_TOKEN", "token")
    fake = FakeSimkl()
    monkeypatch.setattr(simkl_utils.requests, "request", fake)

    owner = {"username": "owner", "role": "owner", "is_owner": True}
    monkeypatch.setattr(app, "SYNC_PROVIDER", "simkl")
    for flag in ("SYNC_COLLECTION", "SYNC_RATINGS", "SYNC_LIKED_LISTS", "SYNC_WATCHLISTS",
                 "SYNC_PLAYBACK", "SYNC_RECOMMENDATIONS"):
        monkeypatch.setattr(app, flag, False)
    monkeypatch.setattr(app, "SYNC_WATCHED", True)
    monkeypatch.setattr(app, "HISTORY_SYNC_DIRECTION", app.DIRECTION_PLEX_TO_SERVICE)
    monkeypatch.setattr(app, "_plex_connection_ok", True)
    monkeypatch.setattr(app, "reset_cache", lambda: None)
    monkeypatch.setattr(app, "test_connections", lambda: True)
    monkeypatch.setattr(app, "plex", object())
    monkeypatch.setattr(app, "load_selected_user", lambda: owner)
    monkeypatch.setattr(app, "load_plex_token", lambda: True)
    monkeypatch.setattr(app, "get_plex_account", lambda: object())
    monkeypatch.setattr(app, "load_last_plex_sync", lambda: None)
    monkeypatch.setattr(app, "save_last_plex_sync", lambda value: None)
    monkeypatch.setattr(app, "update_saved_activities", lambda value: None)
    monkeypatch.setattr(
        app,
        "get_selected_user_history",
        lambda mindate=None: (
            {"imdb://tt1375666": {"title": "Inception", "year": 2010, "watched_at": "2026-01-02T10:00:00Z"}},
            {},
        ),
    )

    app.sync("once")

    assert fake.posted_history is not None
    movie = fake.posted_history["movies"][0]
    assert movie["title"] == "Inception"
    assert movie["ids"] == {"imdb": "tt1375666"}
    assert all("trakt" not in path for _, path in fake.calls)


def test_saved_trakt_provider_means_no_provider(monkeypatch, tmp_path):
    provider_file = tmp_path / "provider.json"
    monkeypatch.setattr(app, "PROVIDER_FILE", str(provider_file))
    for saved, expected in (("trakt", "none"), ("both", "simkl"), ("simkl", "simkl"), ("none", "none")):
        provider_file.write_text(jsonlib.dumps({"provider": saved}))
        monkeypatch.setattr(app, "SYNC_PROVIDER", "none")
        app.load_provider()
        assert app.SYNC_PROVIDER == expected, saved


def test_trakt_routes_and_pages_are_gone():
    client = app.app.test_client()
    with client.session_transaction() as session:
        session["authenticated"] = True

    for path in ("/trakt", "/backup", "/backup/download", "/migration", "/service_sync"):
        assert client.get(path).status_code == 404, path
    assert client.get("/oauth/trakt").status_code == 302
    assert client.get("/authorize/trakt").status_code == 302

    for path in ("/", "/config", "/settings"):
        html = client.get(path).get_data(as_text=True)
        assert "trakt" not in html.lower(), path
