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
    monkeypatch.setattr(su, "DISCOVER_MISS_FILE", str(tmp_path / "misses.json"))
    w = SimpleNamespace(snapshot=snapshot, plex=MagicMock(), account=MagicMock())
    w.plex.myPlexAccount.return_value = w.account
    w.plex.watchlist.return_value = []
    w.simkl = {"movies": [], "shows": []}
    w.library = {}
    w.added_to_simkl = []
    w.removed_from_simkl = []
    monkeypatch.setattr(su, "get_simkl_watchlist", lambda h: w.simkl)
    monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: w.library.get(g))
    w.add_response = {}
    w.key = "plex:acct-1|simkl:user-1"
    monkeypatch.setattr(su, "_watchlist_snapshot_key", lambda plex, headers: w.key)
    monkeypatch.setattr(
        su, "add_items_to_simkl_list", lambda *a, **k: w.added_to_simkl.append(k) or w.add_response
    )
    monkeypatch.setattr(su, "remove_items_from_simkl_list", lambda *a, **k: w.removed_from_simkl.append(k))
    return w


def _save(world, *titles, key=None):
    key = key or world.key
    world.snapshot.write_text(json.dumps({"key": key, "titles": [list(t) for t in titles]}))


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


def _movies(n, start=100):
    """n made-up movies as (simkl entries, snapshot titles)."""
    entries = [_simkl_movie(f"Test Film {i}", f"tt9{start + i:06d}") for i in range(n)]
    titles = [[f"movie:imdb://tt9{start + i:06d}"] for i in range(n)]
    return entries, titles


class TestOnlyConfirmedAddsAreSnapshotted:
    def test_a_not_found_title_is_not_saved_so_it_is_never_removed_from_plex(self, world):
        world.plex.watchlist.return_value = [
            _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001"),
            _plex_item("River Atlas", "show", "tmdb://9100"),
        ]
        world.simkl = {"movies": [], "shows": [_simkl_show("River Atlas", 9100)]}
        world.add_response = {
            "added": {"movies": 0, "shows": 0},
            "not_found": {
                "movies": [{"title": "Moonfall Harbor", "ids": {"imdb": "tt9000001"}}],
                "shows": [],
            },
        }

        _sync(world)
        assert _saved(world) == [RIVER]

        world.add_response = {}
        _sync(world)
        world.account.removeFromWatchlist.assert_not_called()

    def test_an_accepted_add_is_saved(self, world):
        world.plex.watchlist.return_value = [
            _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001"),
            _plex_item("River Atlas", "show", "tmdb://9100"),
        ]
        world.simkl = {"movies": [], "shows": [_simkl_show("River Atlas", 9100)]}
        world.add_response = {"added": {"movies": 1, "shows": 0}, "not_found": {"movies": [], "shows": []}}

        _sync(world)

        assert _saved(world) == [MOON, RIVER]


class TestRatedAndEpisodeWatchedTitlesAreNotRemoved:
    @pytest.mark.parametrize(
        "extra",
        [
            {"user_rating": 7},
            {"seasons": [{"number": 1, "episodes": [{"number": 1, "watched_at": "2026-01-01T00:00:00Z"}]}]},
        ],
    )
    def test_not_removed_from_simkl(self, world, extra):
        _save(world, RIVER)
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001")],
            "shows": [_simkl_show("River Atlas", 9100, **extra)],
        }
        world.plex.watchlist.return_value = [_plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")]

        _sync(world)

        assert world.removed_from_simkl == []


class TestRemovalGate:
    def test_snapshot_is_ignored_when_removal_is_off(self, world):
        # A title in the snapshot is gone from Plex. A second title is on both
        # lists so the empty-read guard does not hide the gate.
        _save(world, MOON, RIVER)
        before = world.snapshot.read_text()
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001")],
            "shows": [_simkl_show("River Atlas", 9100)],
        }
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]

        _sync(world, remove=False, direction="plex_to_service")

        assert world.removed_from_simkl == []
        world.account.removeFromWatchlist.assert_not_called()
        assert world.snapshot.read_text() == before


class TestMassRemovalGuard:
    def _setup(self, world, n_gone, n_kept):
        gone, gone_titles = _movies(n_gone, start=100)
        kept, kept_titles = _movies(n_kept, start=500)
        _save(world, *gone_titles, *kept_titles)
        world.simkl = {"movies": gone + kept, "shows": []}
        world.plex.watchlist.return_value = [
            _plex_item(f"Test Film {i}", "movie", f"imdb://tt9{500 + i:06d}") for i in range(n_kept)
        ]

    def test_more_than_the_absolute_limit_removes_nothing(self, world, caplog):
        self._setup(world, su.MAX_REMOVALS_PER_RUN + 1, 100)

        _sync(world)

        assert world.removed_from_simkl == []
        world.account.addToWatchlist.assert_not_called()
        assert "removals" in caplog.text.lower()
        # The saved titles stay, so nothing is lost or re-added.
        assert len(_saved(world)) == su.MAX_REMOVALS_PER_RUN + 1 + 100

    def test_more_than_the_share_of_the_snapshot_removes_nothing(self, world):
        self._setup(world, 3, 5)  # 3 of 8 is above 25 percent

        _sync(world)

        assert world.removed_from_simkl == []

    def test_a_small_share_is_removed(self, world):
        self._setup(world, 3, 17)  # 3 of 20 is 15 percent

        _sync(world)

        assert len(world.removed_from_simkl[0]["movies"]) == 3

    def test_one_removal_from_a_tiny_list_is_not_blocked(self, world):
        self._setup(world, 1, 2)

        _sync(world)

        assert len(world.removed_from_simkl[0]["movies"]) == 1

    def test_the_guard_counts_removals_from_both_sides_together(self, world):
        # 6 gone from Plex and 6 gone from Simkl: 12 in total.
        gone_plex, gone_plex_titles = _movies(6, start=100)
        kept, kept_titles = _movies(100, start=500)
        _save(world, *gone_plex_titles, *kept_titles, *[[f"movie:imdb://tt9{900 + i:06d}"] for i in range(6)])
        world.simkl = {"movies": gone_plex + kept, "shows": []}
        world.plex.watchlist.return_value = [
            _plex_item(f"Test Film {i}", "movie", f"imdb://tt9{500 + i:06d}") for i in range(100)
        ] + [_plex_item(f"Other {i}", "movie", f"imdb://tt9{900 + i:06d}") for i in range(6)]

        _sync(world)

        assert world.removed_from_simkl == []
        world.account.removeFromWatchlist.assert_not_called()


class TestWatchlistJobLock:
    def test_job_skips_while_a_sync_holds_the_lock(self, monkeypatch):
        calls = []
        monkeypatch.setattr(app, "sync_watchlists_only", lambda: calls.append(1))
        assert app._sync_lock.acquire(blocking=False)
        try:
            app.sync_watchlists_job()
        finally:
            app._sync_lock.release()

        assert calls == []

    def test_job_runs_and_releases_the_lock(self, monkeypatch):
        calls = []
        monkeypatch.setattr(app, "sync_watchlists_only", lambda: calls.append(1))

        app.sync_watchlists_job()

        assert calls == [1]
        assert app._sync_lock.acquire(blocking=False)
        app._sync_lock.release()

    def test_job_releases_the_lock_when_the_sync_crashes(self, monkeypatch):
        def boom():
            raise RuntimeError("boom")

        monkeypatch.setattr(app, "sync_watchlists_only", boom)

        app.sync_watchlists_job()

        assert app._sync_lock.acquire(blocking=False)
        app._sync_lock.release()


class TestSettingPrecedenceAndParsing:
    ENV = "SIMKLARR_WATCHLIST_REMOVAL_SYNC"

    def _load(self, monkeypatch, tmp_path, file_data, start=False):
        settings = tmp_path / "settings.json"
        settings.write_text(json.dumps(file_data))
        monkeypatch.setattr(app, "SETTINGS_FILE", str(settings))
        monkeypatch.setattr(app, "WATCHLIST_REMOVAL_SYNC", start)
        app.load_settings()
        return settings

    def test_env_true_wins_over_a_saved_false(self, monkeypatch, tmp_path):
        monkeypatch.setenv(self.ENV, "true")
        self._load(monkeypatch, tmp_path, {"watchlist_removal_sync": False})
        assert app.WATCHLIST_REMOVAL_SYNC is True

    def test_env_false_wins_over_a_saved_true(self, monkeypatch, tmp_path):
        monkeypatch.setenv(self.ENV, "false")
        self._load(monkeypatch, tmp_path, {"watchlist_removal_sync": True}, start=True)
        assert app.WATCHLIST_REMOVAL_SYNC is False

    def test_a_ui_save_does_not_write_the_env_value(self, monkeypatch, tmp_path):
        monkeypatch.setenv(self.ENV, "true")
        settings = self._load(monkeypatch, tmp_path, {})

        app.save_settings()

        assert "watchlist_removal_sync" not in json.loads(settings.read_text())

    def test_file_value_is_used_without_the_env_var(self, monkeypatch, tmp_path):
        monkeypatch.delenv(self.ENV, raising=False)
        monkeypatch.delenv("PLEXYTRACK_WATCHLIST_REMOVAL_SYNC", raising=False)
        self._load(monkeypatch, tmp_path, {"watchlist_removal_sync": True})
        assert app.WATCHLIST_REMOVAL_SYNC is True

    @pytest.mark.parametrize(
        "raw, expected",
        [("false", False), ("False", False), ("true", True), ("no", False), ("maybe", False), (0, False), (None, False), ([], False)],
    )
    def test_booleans_are_parsed_strictly(self, monkeypatch, tmp_path, raw, expected):
        monkeypatch.delenv(self.ENV, raising=False)
        monkeypatch.delenv("PLEXYTRACK_WATCHLIST_REMOVAL_SYNC", raising=False)
        self._load(monkeypatch, tmp_path, {"watchlist_removal_sync": raw})
        assert app.WATCHLIST_REMOVAL_SYNC is expected


class TestSnapshotBelongsToTheAccounts:
    def _gone_from_plex(self, world):
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001")],
            "shows": [_simkl_show("River Atlas", 9100)],
        }
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]

    def test_a_snapshot_from_other_accounts_is_a_first_run(self, world):
        _save(world, MOON, RIVER, key="plex:acct-2|simkl:user-1")
        self._gone_from_plex(world)

        _sync(world, direction="plex_to_service")

        assert world.removed_from_simkl == []
        data = json.loads(world.snapshot.read_text())
        assert data["key"] == world.key
        assert sorted(sorted(t) for t in data["titles"]) == [RIVER]

    def test_a_snapshot_in_the_old_format_is_a_first_run(self, world):
        world.snapshot.write_text(json.dumps({"titles": [MOON, RIVER]}))
        self._gone_from_plex(world)

        _sync(world, direction="plex_to_service")

        assert world.removed_from_simkl == []
        assert json.loads(world.snapshot.read_text())["key"] == world.key

    def test_a_snapshot_with_the_same_key_still_removes(self, world):
        _save(world, MOON, RIVER)
        self._gone_from_plex(world)

        _sync(world, direction="plex_to_service")

        assert len(world.removed_from_simkl[0]["movies"]) == 1


class TestSnapshotKey:
    def _plex(self, **account):
        plex = MagicMock()
        plex.myPlexAccount.return_value = SimpleNamespace(**account)
        return plex

    def _simkl(self, monkeypatch, payload=None, error=None):
        def fake(method, endpoint, headers, **kwargs):
            assert (method, endpoint) == ("GET", "/users/settings")
            if error:
                raise error
            resp = MagicMock()
            resp.json.return_value = payload
            return resp

        monkeypatch.setattr(su, "simkl_request", fake)

    def test_uses_the_plex_uuid_and_the_simkl_account_id(self, monkeypatch):
        self._simkl(monkeypatch, {"account": {"id": 42}})
        assert su._watchlist_snapshot_key(self._plex(uuid="abc", id=7), {}) == "plex:abc|simkl:42"

    def test_falls_back_to_the_plex_id(self, monkeypatch):
        self._simkl(monkeypatch, {"account": {"id": 42}})
        assert su._watchlist_snapshot_key(self._plex(id=7), {}) == "plex:7|simkl:42"

    def test_falls_back_to_a_hash_of_the_simkl_token_without_keeping_it(self, monkeypatch):
        self._simkl(monkeypatch, error=RuntimeError("down"))
        headers = {"Authorization": "Bearer secret-token-value"}

        key = su._watchlist_snapshot_key(self._plex(uuid="abc"), headers)

        assert key.startswith("plex:abc|simkl:token-")
        assert "secret-token-value" not in key
        assert key == su._watchlist_snapshot_key(self._plex(uuid="abc"), headers)

    def test_no_plex_account_id_gives_no_key(self, monkeypatch):
        self._simkl(monkeypatch, {"account": {"id": 42}})
        assert su._watchlist_snapshot_key(self._plex(), {}) is None


class TestWatchedCheckUsesEveryGuid:
    def test_a_library_copy_found_only_by_another_id_still_counts_as_watched(self, world):
        title = ["movie:imdb://tt9000001", "movie:tmdb://8001"]
        _save(world, title, RIVER)
        world.simkl = {
            "movies": [
                {"status": "plantowatch", "movie": {"title": "Moonfall Harbor", "ids": {"imdb": "tt9000001", "tmdb": 8001}}}
            ],
            "shows": [_simkl_show("River Atlas", 9100)],
        }
        watched = _plex_item("Moonfall Harbor", "movie", "tmdb://8001")
        watched.viewCount = 2
        world.library = {"tmdb://8001": watched}
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]

        _sync(world)

        assert world.removed_from_simkl == []


class TestWatchedExemptionLastsForever:
    def test_a_title_exempted_as_watched_is_not_removed_on_a_later_run(self, world):
        _save(world, MOON, RIVER)
        world.simkl = {
            "movies": [_simkl_movie("Moonfall Harbor", "tt9000001")],
            "shows": [_simkl_show("River Atlas", 9100)],
        }
        watched = _plex_item("Moonfall Harbor", "movie", "imdb://tt9000001")
        watched.viewCount = 1
        world.library = {"imdb://tt9000001": watched}
        world.plex.watchlist.return_value = [_plex_item("River Atlas", "show", "tmdb://9100")]

        _sync(world)  # run 1: gone from Plex because it was watched
        assert world.removed_from_simkl == []
        assert MOON not in _saved(world)

        # The library copy is deleted later, so nothing marks it as watched.
        world.library = {}
        _sync(world)  # run 2

        assert world.removed_from_simkl == []
