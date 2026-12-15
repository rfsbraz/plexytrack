"""Tests for the standalone watchlist-only job (issue #246).

The watchlist-only run (``sync_watchlists_job`` -> ``sync_watchlists_only``)
initializes its own clients and routes to ``sync_watchlist_plex_simkl``.
"""

import os
import sys
import tempfile

_TMP = tempfile.mkdtemp(prefix="simklarr_wsimkl_")
os.environ.setdefault("SIMKLARR_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("SIMKLARR_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["SIMKLARR_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["SIMKLARR_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402


def _patch_common(monkeypatch, plex_obj):
    """Stub the connection/plumbing helpers so only routing logic is exercised."""
    monkeypatch.setattr("app.load_simkl_tokens", lambda: True)
    monkeypatch.setattr("app.reset_cache", lambda: None)
    monkeypatch.setattr("app.test_connections", lambda: True)
    monkeypatch.setattr("app.get_plex_server", lambda: plex_obj)
    monkeypatch.setattr("app.WATCHLISTS_SYNC_DIRECTION", "both", raising=False)


class TestStandaloneSimkl:
    def test_simkl_routes_to_simkl_sync(self, monkeypatch):
        plex_obj = object()
        _patch_common(monkeypatch, plex_obj)
        monkeypatch.setattr("app.SYNC_PROVIDER", "simkl", raising=False)
        monkeypatch.setenv("SIMKL_ACCESS_TOKEN", "s-token")
        monkeypatch.setenv("SIMKL_CLIENT_ID", "s-client")

        simkl_calls = []
        monkeypatch.setattr(
            "app.sync_watchlist_plex_simkl",
            lambda plex, headers, *, direction=None, remove=False: simkl_calls.append((plex, headers, direction)),
        )

        app.sync_watchlists_only()

        assert len(simkl_calls) == 1, "Simkl watchlist sync should run for provider=simkl"
        plex_arg, headers_arg, direction_arg = simkl_calls[0]
        assert plex_arg is plex_obj
        assert direction_arg == "both"
        assert headers_arg["simkl-api-key"] == "s-client"
        assert headers_arg["Authorization"] == "Bearer s-token"

    def test_simkl_without_token_is_skipped(self, monkeypatch):
        plex_obj = object()
        _patch_common(monkeypatch, plex_obj)
        monkeypatch.setattr("app.SYNC_PROVIDER", "simkl", raising=False)
        monkeypatch.delenv("SIMKL_ACCESS_TOKEN", raising=False)
        monkeypatch.delenv("SIMKL_CLIENT_ID", raising=False)

        simkl_calls = []
        monkeypatch.setattr(
            "app.sync_watchlist_plex_simkl",
            lambda *a, **k: simkl_calls.append(1),
        )
        app.sync_watchlists_only()
        assert simkl_calls == [], "Missing Simkl credentials should skip the sync, not crash"

    def test_no_provider_is_skipped(self, monkeypatch):
        _patch_common(monkeypatch, object())
        monkeypatch.setattr("app.SYNC_PROVIDER", "none", raising=False)
        simkl_calls = []
        monkeypatch.setattr(
            "app.sync_watchlist_plex_simkl",
            lambda *a, **k: simkl_calls.append(1),
        )
        app.sync_watchlists_only()
        assert simkl_calls == []
