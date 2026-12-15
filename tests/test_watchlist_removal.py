"""Removal sync between the Plex watchlist and Simkl plan-to-watch.

Off by default. When on, a title that was on both lists at the end of the last
run and is gone from one side is removed from the other side, unless it left
because it was watched. All titles here are made up.
"""

import json
import os
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock

_TMP = tempfile.mkdtemp(prefix="simklarr_wl_removal_")
os.environ.setdefault("SIMKLARR_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("SIMKLARR_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["SIMKLARR_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["SIMKLARR_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

import app  # noqa: E402
import simkl_utils as su  # noqa: E402

FH = {"simkl-api-key": "k"}
MOON = ["movie:imdb://tt9000001"]
RIVER = ["show:tmdb://9100"]


def _plex_item(title, item_type, guid_id):
    it = MagicMock()
    it.title = title
    it.type = item_type
    it.year = 2020
    it.guids = [SimpleNamespace(id=guid_id)]
    return it


def _simkl_movie(title, imdb, status="plantowatch", **extra):
    entry = {"status": status, "movie": {"title": title, "ids": {"imdb": imdb}}}
    entry.update(extra)
    return entry


def _simkl_show(title, tmdb, status="plantowatch", **extra):
    entry = {"status": status, "show": {"title": title, "ids": {"tmdb": tmdb}}}
    entry.update(extra)
    return entry


@pytest.fixture
def world(monkeypatch, tmp_path):
    """Mocked Plex and Simkl plus a temp snapshot file."""
    snapshot = tmp_path / "snapshot.json"
    monkeypatch.setattr(su, "WATCHLIST_SNAPSHOT_FILE", str(snapshot))
    w = SimpleNamespace(snapshot=snapshot, plex=MagicMock(), account=MagicMock())
    w.plex.myPlexAccount.return_value = w.account
    w.plex.watchlist.return_value = []
    w.simkl = {"movies": [], "shows": []}
    w.library = {}
    w.added_to_simkl = []
    w.removed_from_simkl = []
    monkeypatch.setattr(su, "get_simkl_watchlist", lambda h: w.simkl)
    monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: w.library.get(g))
    monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: w.added_to_simkl.append(k))
    monkeypatch.setattr(su, "remove_items_from_simkl_list", lambda *a, **k: w.removed_from_simkl.append(k))
    return w


def _save(world, *titles):
    world.snapshot.write_text(json.dumps({"titles": [list(t) for t in titles]}))


def _saved(world):
    return [sorted(t) for t in json.loads(world.snapshot.read_text())["titles"]]


def _sync(world, **kwargs):
    kwargs.setdefault("remove", True)
    return su.sync_watchlist_plex_simkl(world.plex, FH, **kwargs)


class TestOffByDefault:
    def test_default_never_removes_and_writes_no_snapshot(self, world):
        _save(world, MOON)
        before = world.snapshot.read_text()
        world.simkl = {"movies": [_simkl_movie("Moonfall Harbor", "tt9000001")], "shows": []}
        world.plex.watchlist.return_value = []

        su.sync_watchlist_plex_simkl(world.plex, FH)

        world.account.removeFromWatchlist.assert_not_called()
        assert world.removed_from_simkl == []
        assert world.snapshot.read_text() == before

    def test_default_run_creates_no_snapshot(self, world):
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]

        su.sync_watchlist_plex_simkl(world.plex, FH)

        assert not world.snapshot.exists()

    def test_default_still_adds_both_ways(self, world):
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]
        world.simkl = {"movies": [], "shows": [_simkl_show("River Atlas", 9100)]}
        world.library = {"tmdb://9100": _plex_item("River Atlas", "show", "tmdb://9100")}

        assert su.sync_watchlist_plex_simkl(world.plex, FH) == (1, 1)


class TestFirstRunWithoutSnapshot:
    def test_only_adds_and_then_saves_the_matched_titles(self, world):
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]
        world.simkl = {"movies": [], "shows": [_simkl_show("River Atlas", 9100)]}
        world.library = {"tmdb://9100": _plex_item("River Atlas", "show", "tmdb://9100")}

        assert _sync(world) == (1, 1)

        world.account.removeFromWatchlist.assert_not_called()
        assert world.removed_from_simkl == []
        assert _saved(world) == [MOON, RIVER]

    def test_title_on_one_side_only_is_not_in_the_snapshot(self, world):
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]

        _sync(world, direction="service_to_plex")

        assert _saved(world) == []


class TestRemovalFromPlexGoesToSimkl:
    def test_title_gone_from_plex_is_removed_from_simkl(self, world):
        _save(world, MOON)
        world.simkl = {"movies": [_simkl_movie("Moonfall Harbor", "tt9000001")], "shows": []}
        world.library = {"imdb://tt9000001": _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")}
        world.library["imdb://tt9000001"].viewCount = 0
        # Another title keeps the Plex list non-empty.
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]
        world.simkl["shows"].append(_simkl_show("River Atlas", 9100))

        _sync(world)

        assert [m["ids"] for m in world.removed_from_simkl[0]["movies"]] == [{"imdb": "tt9000001"}]
        world.account.addToWatchlist.assert_not_called()
        assert _saved(world) == [RIVER]

    def test_title_with_watch_activity_on_simkl_is_not_removed(self, world):
        _save(world, MOON)
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001", last_watched_at="2026-01-01T00:00:00Z")],
            "shows": [_simkl_show("River Atlas", 9100)],
        }
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]

        _sync(world)

        assert world.removed_from_simkl == []


class TestRemovalFromSimklGoesToPlex:
    def test_title_gone_from_simkl_is_removed_from_plex(self, world):
        _save(world, MOON, RIVER)
        plex_moon = _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")
        world.plex.watchlist.return_value = [plex_moon, _plex_item("River Atlas", "show", "tmdb://9100")]
        world.simkl = {"movies": [], "shows": [_simkl_show("River Atlas", 9100)]}

        _sync(world)

        world.account.removeFromWatchlist.assert_called_once_with([plex_moon])
        assert world.added_to_simkl == []
        assert _saved(world) == [RIVER]


class TestWatchedTitlesAreNotRemoved:
    def test_watched_on_plex_is_not_removed_from_simkl_or_added_back(self, world):
        _save(world, MOON)
        watched = _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")
        watched.viewCount = 2
        world.library = {"imdb://tt9000001": watched}
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001")],
            "shows": [_simkl_show("River Atlas", 9100)],
        }
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]

        _sync(world)

        assert world.removed_from_simkl == []
        world.account.addToWatchlist.assert_not_called()

    def test_partly_watched_show_counts_as_watched(self, world):
        _save(world, RIVER)
        show = _plex_item("River Atlas", "show", "tmdb://9100")
        show.viewedLeafCount = 3
        world.library = {"tmdb://9100": show}
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001")],
            "shows": [_simkl_show("River Atlas", 9100)],
        }
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]

        _sync(world)

        assert world.removed_from_simkl == []

    @pytest.mark.parametrize("status", ["watching", "completed", "hold", "dropped"])
    def test_moved_on_simkl_is_not_removed_from_plex(self, world, status):
        _save(world, MOON)
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]
        world.simkl = {"movies": [_simkl_movie("Moonfall Harbor", "tt9000001", status=status)], "shows": []}

        _sync(world)

        world.account.removeFromWatchlist.assert_not_called()
        assert world.added_to_simkl == []

    def test_moved_anime_is_not_removed_from_plex(self, world):
        _save(world, RIVER)
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]
        world.simkl = {
            "movies": [],
            "shows": [],
            "anime": [{"status": "completed", "show": {"title": "River Atlas", "ids": {"tmdb": 9100}}}],
        }

        _sync(world)

        world.account.removeFromWatchlist.assert_not_called()


class TestSafetyAndDirection:
    def test_empty_plex_list_is_treated_as_a_failed_read(self, world):
        _save(world, MOON)
        world.plex.watchlist.return_value = []
        world.simkl = {"movies": [_simkl_movie("Moonfall Harbor", "tt9000001")], "shows": []}

        _sync(world, direction="plex_to_service")

        assert world.removed_from_simkl == []

    def test_empty_simkl_list_is_treated_as_a_failed_read(self, world):
        _save(world, MOON)
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]
        world.simkl = {"movies": [], "shows": []}

        _sync(world, direction="service_to_plex")

        world.account.removeFromWatchlist.assert_not_called()

    def test_plex_to_service_never_removes_from_plex(self, world):
        _save(world, MOON, RIVER)
        world.plex.watchlist.return_value = [
            _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001"),
            _plex_item("River Atlas", "show", "tmdb://9100"),
        ]
        world.simkl = {"movies": [], "shows": [_simkl_show("River Atlas", 9100)]}

        _sync(world, direction="plex_to_service")

        world.account.removeFromWatchlist.assert_not_called()

    def test_service_to_plex_never_removes_from_simkl(self, world):
        _save(world, MOON, RIVER)
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001")],
            "shows": [_simkl_show("River Atlas", 9100)],
        }

        _sync(world, direction="service_to_plex")

        assert world.removed_from_simkl == []

    def test_a_failed_plex_removal_is_logged_and_the_rest_continue(self, world):
        _save(world, MOON, RIVER)
        plex_moon = _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")
        plex_river = _plex_item("River Atlas", "show", "tmdb://9100")
        world.plex.watchlist.return_value = [plex_moon, plex_river]
        world.simkl = {"movies": [], "shows": [_simkl_show("Other Title", 9200)]}
        world.account.removeFromWatchlist.side_effect = [RuntimeError("boom"), None]

        _sync(world, direction="service_to_plex")

        assert world.account.removeFromWatchlist.call_count == 2


def test_removal_uses_history_remove_with_ids_only(monkeypatch):
    calls = []
    resp = MagicMock(content=b"{}")
    resp.json.return_value = {}
    monkeypatch.setattr(su, "simkl_request", lambda *a, **k: calls.append((a, k)) or resp)

    su.remove_items_from_simkl_list(
        FH, movies=[{"title": "Moonfall Harbor", "ids": {"imdb": "tt9000001"}}],
        shows=[{"title": "River Atlas", "ids": {"tmdb": 9100}}],
    )

    (method, endpoint, _headers), kwargs = calls[0]
    assert (method, endpoint) == ("POST", "/sync/history/remove")
    assert kwargs["json"] == {
        "movies": [{"ids": {"imdb": "tt9000001"}}],
        "shows": [{"ids": {"tmdb": 9100}}],
    }


class TestSetting:
    def test_off_by_default(self):
        assert app.WATCHLIST_REMOVAL_SYNC is False

    def test_old_settings_file_keeps_it_off(self, monkeypatch, tmp_path):
        settings = tmp_path / "settings.json"
        # An older release saved this unused flag as true.
        settings.write_text(json.dumps({"watchlist_removal_enabled": True, "watchlists": True}))
        monkeypatch.setattr(app, "SETTINGS_FILE", str(settings))
        monkeypatch.setattr(app, "WATCHLIST_REMOVAL_SYNC", False)

        app.load_settings()

        assert app.WATCHLIST_REMOVAL_SYNC is False

    def test_setting_loads_and_saves(self, monkeypatch, tmp_path):
        settings = tmp_path / "settings.json"
        settings.write_text(json.dumps({"watchlist_removal_sync": True}))
        monkeypatch.setattr(app, "SETTINGS_FILE", str(settings))
        monkeypatch.setattr(app, "WATCHLIST_REMOVAL_SYNC", False)

        app.load_settings()
        assert app.WATCHLIST_REMOVAL_SYNC is True

        app.save_settings()
        assert json.loads(settings.read_text())["watchlist_removal_sync"] is True

    def test_sync_passes_the_setting_to_the_watchlist_sync(self, monkeypatch):
        seen = []
        monkeypatch.setattr(app, "sync_watchlist_plex_simkl", lambda *a, **k: seen.append(k))
        monkeypatch.setattr(app, "WATCHLIST_REMOVAL_SYNC", True)
        monkeypatch.setattr(app, "SYNC_PROVIDER", "simkl")
        monkeypatch.setattr(app, "load_simkl_tokens", lambda: True)
        monkeypatch.setattr(app, "test_connections", lambda: True)
        monkeypatch.setattr(app, "get_plex_server", lambda: MagicMock())
        monkeypatch.setenv("SIMKL_ACCESS_TOKEN", "t")
        monkeypatch.setenv("SIMKL_CLIENT_ID", "c")
        monkeypatch.setattr(app, "get_simkl_client_id", lambda: "c")

        app.sync_watchlists_only()

        assert seen and seen[0]["remove"] is True
