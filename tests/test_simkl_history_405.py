"""Simkl made GET /sync/history POST-only (405 "Use POST") on 28 Nov 2026.

A fake Simkl server rejects that GET, so these tests fail on any code that
still reads it and pass once the connection test and the history read only
use endpoints that still accept GET.
"""

import json as jsonlib

import pytest
import requests

import app
import simkl_utils

HEADERS = {"Authorization": "Bearer token", "simkl-api-key": "cid"}

ALL_ITEMS = {
    "movies": [
        {
            "status": "completed",
            "last_watched_at": "2026-01-02T10:00:00Z",
            "movie": {"title": "Inception", "year": 2010, "ids": {"imdb": "tt1375666"}},
        },
        {
            "status": "plantowatch",
            "movie": {"title": "Arrival", "year": 2016, "ids": {"imdb": "tt2543164"}},
        },
    ],
    "shows": [
        {
            "status": "watching",
            "show": {"title": "Severance", "ids": {"imdb": "tt11280740"}},
            "seasons": [
                {
                    "number": 1,
                    "episodes": [
                        {"number": 1, "watched_at": "2026-02-01T20:00:00Z"},
                        {"number": 2},
                    ],
                }
            ],
        },
        {
            "status": "dropped",
            "show": {"title": "Lost", "ids": {"imdb": "tt0411008"}},
            "seasons": [
                {"number": 1, "episodes": [{"number": 1, "watched_at": "2026-03-01T20:00:00Z"}]}
            ],
        },
        {
            "status": "plantowatch",
            "show": {"title": "Dark", "ids": {"imdb": "tt5753856"}},
            "seasons": [
                {"number": 1, "episodes": [{"number": 1, "watched_at": "2026-04-01T20:00:00Z"}]}
            ],
        },
    ],
    "anime": [
        {
            "status": "completed",
            "last_watched_at": "2026-06-01T10:00:00Z",
            "show": {
                "title": "Your Name",
                "year": 2016,
                "anime_type": "movie",
                "ids": {"anidb": 11829},
            },
        },
        {
            "status": "completed",
            "show": {"title": "Death Note", "ids": {"anidb": 4563}},
            "seasons": [
                {"number": 1, "episodes": [{"number": 1, "watched_at": "2026-05-01T20:00:00Z"}]}
            ],
        }
    ],
}


class FakeSimkl:
    """Mimics api.simkl.com after the 28 Nov 2026 change."""

    def __init__(self):
        self.calls = []

    @staticmethod
    def _all_items(params):
        """Like Simkl: completed and dropped items carry no episodes by default."""
        if params.get("include_all_episodes") in ("yes", "original"):
            return ALL_ITEMS
        payload = jsonlib.loads(jsonlib.dumps(ALL_ITEMS))
        for items in payload.values():
            for item in items:
                if item["status"] in ("completed", "dropped"):
                    item.pop("seasons", None)
        return payload

    def __call__(self, method, url, headers=None, timeout=None, params=None, json=None, **kwargs):
        path = url.replace("https://api.simkl.com", "")
        self.calls.append((method.upper(), path))
        resp = requests.Response()
        resp.url = url
        if path == "/sync/history" and method.upper() != "POST":
            resp.status_code = 405
            resp.headers["Allow"] = "POST"
            resp._content = b'{"error":"method_not_allowed","message":"Use POST"}'
        elif path in ("/sync/activities", "/sync/all-items"):
            resp.status_code = 200
            payload = (
                {"all": "2026-01-01T00:00:00Z"}
                if path == "/sync/activities"
                else self._all_items(params or {})
            )
            resp._content = jsonlib.dumps(payload).encode()
        else:
            resp.status_code = 404
            resp._content = b"{}"
        return resp


@pytest.fixture
def simkl(monkeypatch):
    fake = FakeSimkl()
    monkeypatch.setattr(simkl_utils.requests, "request", fake)
    return fake


def test_fake_rejects_history_get(simkl):
    with pytest.raises(requests.HTTPError):
        simkl_utils.simkl_request("GET", "/sync/history", dict(HEADERS))


def test_connection_test_passes_when_history_get_is_405(simkl, monkeypatch):
    class FakePlex:
        def account(self):
            return object()

    monkeypatch.setattr(app, "get_plex_server", lambda: FakePlex())
    monkeypatch.setattr(app, "get_session_credentials", lambda: (None, None))
    monkeypatch.setenv("PLEX_TOKEN", "plex-token")
    monkeypatch.setenv("PLEX_BASEURL", "http://plex.invalid:32400")
    monkeypatch.setenv("SIMKL_CLIENT_ID", "cid")
    monkeypatch.setenv("SIMKL_ACCESS_TOKEN", "token")
    monkeypatch.delenv("TRAKT_CLIENT_ID", raising=False)
    monkeypatch.delenv("TRAKT_ACCESS_TOKEN", raising=False)
    monkeypatch.setattr(app, "SYNC_PROVIDER", "simkl")

    assert app.test_connections() is True
    assert ("GET", "/sync/activities") in simkl.calls
    assert ("GET", "/sync/history") not in simkl.calls


def test_history_read_works_when_history_get_is_405(simkl):
    movies, episodes = simkl_utils.get_simkl_history(dict(HEADERS))

    assert ("GET", "/sync/history") not in simkl.calls
    assert sorted(movies) == ["anidb://11829", "imdb://tt1375666"]
    assert movies["imdb://tt1375666"][2] == "2026-01-02T10:00:00Z"
    titles = sorted(v[0] for v in episodes.values())
    # Completed and watching lists only, anime included. Dropped and plan to watch are skipped.
    assert titles == ["Death Note", "Severance"]
    watched = {v[0]: v[2] for v in episodes.values()}
    assert watched["Severance"] == "2026-02-01T20:00:00Z"
