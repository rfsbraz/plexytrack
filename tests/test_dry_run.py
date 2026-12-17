"""python -m simklarr --dry-run shows what one sync would do and changes nothing."""

import json
import os
import random
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import app
import plex_utils
import simkl_auth
import simkl_utils
from simklarr import cli, preview
from test_validate_cli import healthy, home, put, snapshot  # noqa: F401  (home is a fixture)
from utils import episodes_missing_from

OWNER = {"id": 1, "username": "owner", "is_owner": True, "role": "owner"}
SETTING_GLOBALS = [
    "SYNC_WATCHED", "SYNC_RATINGS", "SYNC_WATCHLISTS", "SYNC_COLLECTION", "SYNC_PLAYBACK",
    "SYNC_RECOMMENDATIONS", "HISTORY_SYNC_DIRECTION", "RATINGS_SYNC_DIRECTION",
    "WATCHLISTS_SYNC_DIRECTION", "SAFE_MODE", "SYNC_PROVIDER",
]


class Resp:
    def __init__(self, data):
        self.data, self.content = data, b"x"

    def json(self):
        return self.data


class SimklFake:
    """Answers reads. Any write that reaches it fails the test."""

    def __init__(self, items=None, ratings=None):
        self.items = items or {}
        self.ratings = ratings or {}
        self.calls = []

    def __call__(self, method, endpoint, headers, **kwargs):
        self.calls.append((method, endpoint))
        if method != "GET":
            raise AssertionError(f"write reached Simkl: {method} {endpoint}")
        if endpoint == "/sync/all-items":
            return Resp(self.items)
        if endpoint == "/sync/ratings":
            return Resp(self.ratings)
        raise AssertionError(f"unexpected read {endpoint}")


def simkl_movie(title, year, imdb, status="completed", watched="2026-01-02T00:00:00Z"):
    return {"status": status, "last_watched_at": watched,
            "movie": {"title": title, "year": year, "ids": {"imdb": imdb}}}


def simkl_show(title, imdb, status="completed", episodes=()):
    return {"status": status, "show": {"title": title, "ids": {"imdb": imdb}},
            "seasons": [{"number": s, "episodes": [{"number": n, "watched_at": "2026-02-01T00:00:00Z"}]}
                        for s, n in episodes]}


def plex_entry(title, item_type, guid, year=2020):
    item = MagicMock()
    item.title, item.type, item.year = title, item_type, year
    item.guids = [SimpleNamespace(id=guid)]
    return item


def lib_movie(watched=False):
    return SimpleNamespace(type="movie", isWatched=watched, title="library movie")


def lib_show():
    return SimpleNamespace(type="show", title="library show")


@pytest.fixture
def world(home, monkeypatch):  # noqa: F811
    for name in SETTING_GLOBALS:
        monkeypatch.setattr(app, name, getattr(app, name))
    monkeypatch.setattr(app, "SETTINGS_FILE", str(home / "settings.json"))
    monkeypatch.setattr(app, "PROVIDER_FILE", str(home / "provider.json"))
    monkeypatch.setattr(app, "SELECTED_USER_FILE", str(home / "selected_user.json"))
    monkeypatch.setenv("SIMKL_CLIENT_ID", "client-id")
    monkeypatch.setattr(app, "session_plex_credentials", {"token": None, "baseurl": None})
    healthy(home)
    put(home, "selected_user.json", OWNER)
    put(home, "settings.json", {
        "watched": True, "ratings": True, "watchlists": True, "collection": False, "playback": False,
        "recommendations": False, "history_direction": "both", "ratings_direction": "both",
        "watchlists_direction": "both",
    })
    account = MagicMock()
    account.addToWatchlist.side_effect = AssertionError("wrote to the Plex watchlist")
    account.removeFromWatchlist.side_effect = AssertionError("removed from the Plex watchlist")
    plex = MagicMock()
    plex.myPlexAccount.return_value = account
    plex.watchlist.return_value = []
    plex.library.sections.return_value = []
    simkl = SimklFake()

    def connect():
        app._plex_connection_ok = True  # what the real get_plex_server does on success
        return plex

    monkeypatch.setattr(app, "get_plex_server", connect)
    monkeypatch.setattr(app, "get_plex_account", lambda: account)
    monkeypatch.setattr(app, "_plex_connection_ok", True)
    monkeypatch.setattr(simkl_utils, "simkl_request", simkl)
    monkeypatch.setattr(plex_utils, "get_cached_ratings", lambda p: {})
    library = {}
    monkeypatch.setattr(simkl_utils, "find_item_by_guid", lambda p, g: library.get(g))
    monkeypatch.setattr(preview, "find_item_by_guid", lambda p, g: library.get(g))
    monkeypatch.setattr(preview, "get_show_from_library", lambda p, title: library.get("show:" + title))
    plex_history = {"movies": {}, "episodes": {}}
    monkeypatch.setattr(app, "get_selected_user_history", lambda mindate=None: (plex_history["movies"], plex_history["episodes"]))
    ns = SimpleNamespace(library=library, home=home, plex=plex, account=account, simkl=simkl, history=plex_history, monkeypatch=monkeypatch)

    def settings(**values):
        data = json.loads((home / "settings.json").read_text())
        data.update(values)
        put(home, "settings.json", data)

    ns.settings = settings
    return ns


def report_for(world):
    return preview.run()


# --- history -----------------------------------------------------------------


def test_history_lists_what_each_side_is_missing_with_reasons(world):
    world.history["movies"].update({
        "imdb://ttPlexOnly": {"title": "Plex Only Film", "year": 2001, "watched_at": "2026-03-01T00:00:00Z"},
        "imdb://ttBoth": {"title": "Both Film", "year": 2002, "watched_at": None},
    })
    world.history["episodes"].update({
        "imdb://ttEp1": {"show": "Plex Show", "code": "S01E01", "watched_at": "2026-03-02T00:00:00Z"},
        "imdb://ttEp2": {"show": "Shared Show", "code": "S01E02", "watched_at": None},
    })
    world.simkl.items = {
        "movies": [simkl_movie("Both Film", 2002, "ttBoth"), simkl_movie("Simkl Only Film", 2003, "ttSimklOnly"),
                   simkl_movie("Not In Library", 2004, "ttGone"), simkl_movie("Seen Film", 2005, "ttSeen")],
        "shows": [simkl_show("Simkl Show", "ttShow", episodes=[(1, 1)]),
                  simkl_show("Shared Show", "ttShared", episodes=[(1, 2)]),
                  simkl_show("Other Show", "ttOther", episodes=[(1, 1)])],
    }
    world.library["imdb://ttSimklOnly"] = lib_movie()
    world.library["imdb://ttSeen"] = lib_movie(watched=True)
    world.library["imdb://ttShow"] = lib_show()
    h = report_for(world)["history"]
    assert [m["title"] for m in h["plex_to_simkl"]["movies"]] == ["Plex Only Film"]
    assert h["plex_to_simkl"]["movies"][0]["reason"] == "watched on Plex, not in Simkl history"
    assert [(e["show"], e["code"]) for e in h["plex_to_simkl"]["episodes"]] == [("Plex Show", "S01E01")]
    assert [m["title"] for m in h["simkl_to_plex"]["movies"]] == ["Simkl Only Film"]
    assert "in your Plex library" in h["simkl_to_plex"]["movies"][0]["reason"]
    assert [(e["show"], e["code"]) for e in h["simkl_to_plex"]["episodes"]] == [("Simkl Show", "S01E01")]
    assert h["simkl_to_plex"]["skipped_not_in_library"] == 2  # a movie and an episode of Other Show
    assert h["simkl_to_plex"]["skipped_already_watched"] == 1


def test_history_respects_direction_and_the_watched_setting(world):
    world.history["movies"]["imdb://ttA"] = {"title": "A", "year": 2000, "watched_at": None}
    world.simkl.items = {"movies": [simkl_movie("B", 2001, "ttB")]}
    world.library["imdb://ttB"] = lib_movie()
    world.settings(history_direction="service_to_plex")
    h = report_for(world)["history"]
    assert h["plex_to_simkl"]["movies"] == [] and "service_to_plex" in h["plex_to_simkl"]["skipped"]
    assert len(h["simkl_to_plex"]["movies"]) == 1
    world.settings(history_direction="plex_to_service")
    h = report_for(world)["history"]
    assert h["simkl_to_plex"]["movies"] == [] and "plex_to_service" in h["simkl_to_plex"]["skipped"]
    world.settings(history_direction="both", watched=False)
    h = report_for(world)["history"]
    assert h["plex_to_simkl"]["movies"] == [] and "history sync is off" in h["plex_to_simkl"]["skipped"]


def test_history_for_a_managed_user_never_goes_to_plex(world):
    put(world.home, "selected_user.json", {**OWNER, "is_owner": False, "role": "managed"})
    world.simkl.items = {"movies": [simkl_movie("B", 2001, "ttB")]}
    h = report_for(world)["history"]
    assert h["simkl_to_plex"]["movies"] == [] and "managed user" in h["simkl_to_plex"]["skipped"]


def test_history_skips_simkl_to_plex_when_plex_returned_nothing(world):
    world.simkl.items = {"movies": [simkl_movie("B", 2001, "ttB")]}
    h = report_for(world)["history"]
    assert h["simkl_to_plex"]["movies"] == [] and "0 items" in h["simkl_to_plex"]["skipped"]


# --- ratings -----------------------------------------------------------------


def test_ratings_show_new_and_changed_and_count_unchanged(world, monkeypatch):
    world.history["movies"]["imdb://ttX"] = {"title": "X", "year": 2000, "watched_at": None}
    items = {
        "101": plex_entry("New Rated Film", "movie", "imdb://ttNew"),
        "102": plex_entry("Changed Film", "movie", "imdb://ttChanged"),
        "103": plex_entry("Same Film", "movie", "imdb://ttSame"),
    }
    section = SimpleNamespace(key=1, type="movie", title="Films")
    world.plex.library.sections.return_value = [section]
    world.plex.fetchItem.side_effect = lambda key: items[str(key)]
    monkeypatch.setattr(plex_utils, "get_cached_ratings", lambda p: {"1": {"101": 8.0, "102": 6.0, "103": 5.0}})
    world.simkl.ratings = {"movies": [
        {"ids": {"imdb": "ttChanged"}, "rating": 9},
        {"ids": {"imdb": "ttSame"}, "rating": 5},
        {"ids": {"imdb": "ttSimklOnly"}, "rating": 7},
    ]}
    plex_item = MagicMock(title="Simkl Rated Film", userRating=None)
    monkeypatch.setattr(simkl_utils, "find_item_by_guid", lambda p, g: plex_item if g == "imdb://ttSimklOnly" else None)
    r = report_for(world)["ratings"]
    to_simkl = {i["title"]: i for i in r["plex_to_simkl"]["items"]}
    assert set(to_simkl) == {"New Rated Film", "Changed Film"}
    assert to_simkl["New Rated Film"]["reason"] == "rated 8 on Plex, not rated on Simkl"
    assert to_simkl["Changed Film"]["reason"] == "rated 6 on Plex, 9 on Simkl"
    assert r["plex_to_simkl"]["unchanged"] == 1
    assert [i["title"] for i in r["simkl_to_plex"]["items"]] == ["Simkl Rated Film"]
    assert r["simkl_to_plex"]["items"][0]["reason"] == "rated 7 on Simkl, not rated on Plex"
    plex_item.rate.assert_not_called()


def test_ratings_imports_are_planned_after_the_exports(world, monkeypatch):
    world.history["movies"]["imdb://ttX"] = {"title": "X", "year": 2000, "watched_at": None}
    both = plex_entry("Both Rated Film", "movie", "imdb://ttBoth")
    world.plex.library.sections.return_value = [SimpleNamespace(key=1, type="movie", title="Films")]
    world.plex.fetchItem.side_effect = lambda key: both
    monkeypatch.setattr(plex_utils, "get_cached_ratings", lambda p: {"1": {"101": 8.0}})
    world.simkl.ratings = {"movies": [{"ids": {"imdb": "ttBoth"}, "rating": 9}]}
    plex_item = SimpleNamespace(title="Both Rated Film", userRating=8.0)
    world.library["imdb://ttBoth"] = plex_item
    r = report_for(world)["ratings"]
    assert [i["rating"] for i in r["plex_to_simkl"]["items"]] == [8]
    assert r["simkl_to_plex"]["items"] == [] and r["simkl_to_plex"]["unchanged"] == 1


def test_a_failed_ratings_read_is_an_error_not_an_empty_list(world, monkeypatch):
    real = world.simkl

    def failing(method, endpoint, headers, **kwargs):
        if endpoint == "/sync/ratings":
            raise RuntimeError("timeout")
        return real(method, endpoint, headers, **kwargs)

    monkeypatch.setattr(simkl_utils, "simkl_request", failing)
    r = report_for(world)
    assert [e["section"] for e in r["errors"]] == ["ratings"]
    assert r["ratings"] is None


def test_a_failed_watchlist_read_is_an_error(world):
    world.plex.watchlist.side_effect = Exception("plex.tv is down")
    world.account.watchlist.side_effect = Exception("plex.tv is down")
    r = report_for(world)
    assert [e["section"] for e in r["errors"]] == ["watchlist"]
    assert "could not read the Plex watchlist" in r["errors"][0]["message"]


def test_ratings_off_reads_nothing(world):
    world.settings(ratings=False)
    r = report_for(world)["ratings"]
    assert r["enabled"] is False
    assert ("GET", "/sync/ratings") not in world.simkl.calls


# --- watchlist ---------------------------------------------------------------


def test_watchlist_lists_adds_both_ways_without_making_them(world, monkeypatch):
    world.plex.watchlist.return_value = [plex_entry("Plex Wish Film", "movie", "imdb://ttPW")]
    world.simkl.items = {"movies": [simkl_movie("Simkl Wish Film", 2010, "ttSW", status="plantowatch", watched=None)]}
    library_item = plex_entry("Simkl Wish Film", "movie", "imdb://ttSW", year=2010)
    monkeypatch.setattr(simkl_utils, "find_item_by_guid", lambda p, g: library_item if g == "imdb://ttSW" else None)
    w = report_for(world)["watchlist"]
    assert [i["title"] for i in w["plex_to_simkl"]["items"]] == ["Plex Wish Film"]
    assert w["plex_to_simkl"]["items"][0]["reason"] == "on the Plex watchlist, not tracked on Simkl"
    assert [i["title"] for i in w["simkl_to_plex"]["items"]] == ["Simkl Wish Film"]
    assert w["simkl_to_plex"]["items"][0]["reason"] == "on Simkl plan-to-watch, not on the Plex watchlist"
    world.account.addToWatchlist.assert_not_called()


def test_watchlist_off_is_reported_as_off(world):
    world.settings(watchlists=False)
    w = report_for(world)["watchlist"]
    assert w["enabled"] is False and w["plex_to_simkl"]["items"] == []


def test_watchlist_direction_limits_the_report(world, monkeypatch):
    world.plex.watchlist.return_value = [plex_entry("Plex Wish Film", "movie", "imdb://ttPW")]
    world.settings(watchlists_direction="service_to_plex")
    w = report_for(world)["watchlist"]
    assert w["plex_to_simkl"]["items"] == []


def test_features_that_are_not_previewed_are_listed(world):
    world.settings(collection=True, playback=True)
    assert report_for(world)["not_previewed"] == ["collection", "playback"]


# --- blocked -----------------------------------------------------------------


def test_no_selected_user_blocks_the_whole_preview(world):
    (world.home / "selected_user.json").unlink()
    r = report_for(world)
    assert "no Plex user selected" in r["blocked"]
    assert world.simkl.calls == []


def test_no_provider_blocks_the_preview(world):
    put(world.home, "provider.json", {"provider": "none"})
    assert "no provider" in report_for(world)["blocked"]


def test_missing_credentials_block_the_preview(world):
    put(world.home, "auth.json", {})
    assert "credentials" in report_for(world)["blocked"]


def test_plex_connection_failure_blocks_the_preview(world, monkeypatch):
    monkeypatch.setattr(app, "get_plex_server", lambda: None)
    assert "Plex" in report_for(world)["blocked"]


def test_simkl_read_failure_is_reported_and_hides_the_token(world, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom simkl-secret-token-456")
    monkeypatch.setattr(simkl_utils, "simkl_request", boom)
    r = report_for(world)
    assert {e["section"] for e in r["errors"]} == {"history", "ratings", "watchlist"}
    assert "simkl-secret-token-456" not in json.dumps(r)
    assert cli.main(["--dry-run", "--report-json", "-"]) == 1


# --- nothing syncs or writes ---------------------------------------------------


def test_dry_run_never_syncs_or_writes(world, capsys, monkeypatch):
    world.history["movies"]["imdb://ttA"] = {"title": "A", "year": 2000, "watched_at": None}
    world.history["episodes"]["imdb://ttE"] = {"show": "S", "code": "S01E01", "watched_at": None}
    world.simkl.items = {
        "movies": [simkl_movie("B", 2001, "ttB"), simkl_movie("W", 2002, "ttW", status="plantowatch", watched=None)],
        "shows": [simkl_show("Z", "ttZ", episodes=[(1, 1)])],
    }
    world.plex.watchlist.return_value = [plex_entry("Plex Wish Film", "movie", "imdb://ttPW")]
    plex_item = plex_entry("W", "movie", "imdb://ttW", year=2002)
    plex_item.userRating = None
    plex_item.rate.side_effect = AssertionError("rated an item in Plex")
    plex_item.markWatched.side_effect = AssertionError("marked an item watched in Plex")
    monkeypatch.setattr(simkl_utils, "find_item_by_guid", lambda p, g: plex_item)
    world.simkl.ratings = {"movies": [{"ids": {"imdb": "ttB"}, "rating": 7}]}
    state = Path(os.environ["SIMKLARR_STATE_DIR"])
    (state / "state.json").write_text(json.dumps({"schema": 2, "lastSync": None, "guid_cache": {}}))
    before = snapshot(world.home, state)

    def forbidden(name):
        def _fail(*a, **k):
            raise AssertionError(f"{name} must not run during --dry-run")
        return _fail

    for mod, names in (
        (app, ["sync", "_sync_inner", "sync_watchlists_only", "save_auth", "save_settings", "save_provider",
               "save_simkl_token", "save_selected_user", "load_simkl_tokens", "start_scheduler", "startup_init",
               "mark_as_watched_for_user"]),
        (simkl_utils, ["update_simkl", "update_saved_activities", "_save_activities", "sync_plex_collection_to_simkl"]),
        (plex_utils, ["update_plex", "save_last_plex_sync", "save_state", "_save_state"]),
        (simkl_auth, ["refresh_tokens"]),
    ):
        for name in names:
            monkeypatch.setattr(mod, name, forbidden(name))

    assert cli.main(["--dry-run", "--report-json", "-"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["blocked"] is None
    assert all(method == "GET" for method, _ in world.simkl.calls)
    assert snapshot(world.home, state) == before


# --- CLI ---------------------------------------------------------------------


def test_report_json_dash_prints_only_json(world, capsys):
    assert cli.main(["--dry-run", "--report-json", "-"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["dry_run"] is True
    assert set(data) >= {"history", "ratings", "watchlist", "summary", "blocked", "not_previewed"}


def test_report_json_path_writes_that_file_and_a_summary(world, capsys, tmp_path):
    target = tmp_path / "out" / "report.json"
    target.parent.mkdir()
    assert cli.main(["--dry-run", "--report-json", str(target)]) == 0
    assert json.loads(target.read_text())["dry_run"] is True
    assert "history" in capsys.readouterr().out


def test_dry_run_alone_prints_a_summary(world, capsys):
    world.history["movies"]["imdb://ttA"] = {"title": "A", "year": 2000, "watched_at": None}
    assert cli.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "history" in out and "A" in out


def test_blocked_preview_exits_nonzero(world, capsys):
    (world.home / "selected_user.json").unlink()
    assert cli.main(["--dry-run", "--report-json", "-"]) == 1
    assert json.loads(capsys.readouterr().out)["blocked"]


@pytest.mark.parametrize("argv", [
    ["--report-json", "-"],
    ["--validate", "--dry-run"],
    ["--dry-run", "--json"],
    ["--dry-run", "--offline"],
])
def test_bad_flag_combinations_are_rejected(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2


# --- existing behaviour is unchanged ---------------------------------------------


def _old_missing(source, target):
    """The loops this helper replaced in app._sync_inner, kept as the reference."""
    by_show_code = set()
    for _guid, (show, code) in target.items():
        if isinstance(show, str):
            by_show_code.add((show.lower(), code.upper()))
    out = set()
    for key in set(source):
        if key in target:
            continue
        show, code = source[key]
        if (show.lower(), code.upper()) in by_show_code:
            continue
        out.add(key)
    return out


def test_episode_diff_matches_the_loops_it_replaced():
    rng = random.Random(7)
    shows = ["Alpha", "beta", "GAMMA", "Delta"]
    codes = ["S01E01", "s01e02", "S02E01"]
    for _ in range(200):
        def side(prefix):
            return {
                f"{prefix}{i}" if rng.random() < 0.7 else f"shared{i}": (rng.choice(shows), rng.choice(codes))
                for i in range(rng.randint(0, 8))
            }
        source, target = side("a"), side("b")
        target[("tuple", "x")] = (None, "S01E01")
        assert episodes_missing_from(source, target) == _old_missing(source, target)


def test_missing_plex_account_is_an_error_not_an_empty_preview(world, capsys):
    world.monkeypatch.setattr(app, "get_plex_account", lambda: None)  # plex.tv answered 500
    code = cli.main(["--dry-run", "--report-json", "-"])
    report = json.loads(capsys.readouterr().out)
    assert code == 1
    assert report["errors"] and report["errors"][0]["section"] == "plex"
    assert "plex.tv" in report["errors"][0]["message"]
    assert report["history"] is None and report["watchlist"] is None


def test_report_path_in_a_missing_folder_fails_before_anything_is_read(world, capsys, tmp_path):
    target = tmp_path / "no-such-folder" / "report.json"
    with pytest.raises(SystemExit) as stop:
        cli.main(["--dry-run", "--report-json", str(target)])
    assert stop.value.code == 2
    assert "no-such-folder" in capsys.readouterr().err
    assert world.simkl.calls == []
    assert not target.parent.exists()


# --- watchlist removal sync ----------------------------------------------------


def removal_world(world, monkeypatch):
    """Removal sync on, with a snapshot of two titles that have each left one list.

    Moon left the Plex watchlist and is still on Simkl plan-to-watch. River left
    Simkl plan-to-watch and is still on the Plex watchlist. Two more titles are on
    both lists so neither list is empty and the guard does not pause.
    """
    world.settings(watchlist_removal_sync=True)
    world.monkeypatch.setattr(app, "WATCHLIST_REMOVAL_SYNC", False)
    world.account.uuid = "acct-1"
    world.plex.watchlist.return_value = [
        plex_entry("River Atlas", "movie", "imdb://tt9000002"),
        plex_entry("Kept One", "movie", "imdb://tt9000003"),
        plex_entry("Kept Two", "movie", "imdb://tt9000004"),
    ]
    world.simkl.items = {"movies": [
        simkl_movie("Moonfall Harbor", 2020, "tt9000001", status="plantowatch", watched=None),
        simkl_movie("Kept One", 2020, "tt9000003", status="plantowatch", watched=None),
        simkl_movie("Kept Two", 2020, "tt9000004", status="plantowatch", watched=None),
    ], "shows": []}
    inner = world.simkl

    def simkl(method, endpoint, headers, **kwargs):
        if method == "GET" and endpoint == "/users/settings":
            inner.calls.append((method, endpoint))
            return Resp({"account": {"id": 7}})
        return inner(method, endpoint, headers, **kwargs)

    monkeypatch.setattr(simkl_utils, "simkl_request", simkl)
    key = f"plex:acct-1|simkl:7"
    path = Path(os.environ["SIMKLARR_STATE_DIR"]) / "simkl_watchlist_snapshot.json"
    monkeypatch.setattr(simkl_utils, "WATCHLIST_SNAPSHOT_FILE", str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"key": key, "titles": [
        ["movie:imdb://tt9000001"], ["movie:imdb://tt9000002"],
        ["movie:imdb://tt9000003"], ["movie:imdb://tt9000004"],
    ]}))
    return path


def test_dry_run_lists_removals_when_removal_sync_is_on(world, monkeypatch):
    removal_world(world, monkeypatch)
    w = report_for(world)["watchlist"]
    simkl_removed = [i for i in w["plex_to_simkl"]["items"] if i.get("action") == "remove"]
    plex_removed = [i for i in w["simkl_to_plex"]["items"] if i.get("action") == "remove"]
    assert [i["ids"] for i in simkl_removed] == [{"imdb": "tt9000001"}]
    assert [i["title"] for i in plex_removed] == ["River Atlas"]
    world.account.removeFromWatchlist.assert_not_called()


def test_dry_run_does_not_write_the_watchlist_snapshot(world, monkeypatch):
    path = removal_world(world, monkeypatch)
    before = path.read_bytes()
    r = report_for(world)
    assert path.read_bytes() == before


def test_dry_run_ignores_removals_when_removal_sync_is_off(world, monkeypatch):
    path = removal_world(world, monkeypatch)
    world.settings(watchlist_removal_sync=False)
    w = report_for(world)["watchlist"]
    assert not [i for side in ("plex_to_simkl", "simkl_to_plex") for i in w[side]["items"] if i.get("action") == "remove"]


def test_existing_report_survives_a_preview_that_fails(world, monkeypatch, tmp_path):
    target = tmp_path / "report.json"
    target.write_text('{"old": true}\n')

    def boom():
        raise RuntimeError("preview crashed")

    monkeypatch.setattr(preview, "run", boom)
    with pytest.raises(RuntimeError):
        cli.main(["--dry-run", "--report-json", str(target)])
    assert target.read_text() == '{"old": true}\n'
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []  # no temp file left

def test_dry_run_names_a_simkl_removal_known_only_by_anidb(world, monkeypatch):
    removal_world(world, monkeypatch)
    key = "plex:acct-1|simkl:7"
    movies = world.simkl.items["movies"]
    movies[0] = {"status": "plantowatch", "movie": {"title": "Moonfall Harbor", "ids": {"anidb": 4242}}}
    path = Path(os.environ["SIMKLARR_STATE_DIR"]) / "simkl_watchlist_snapshot.json"
    path.write_text(json.dumps({"key": key, "titles": [
        ["movie:anidb://4242"], ["movie:imdb://tt9000002"],
        ["movie:imdb://tt9000003"], ["movie:imdb://tt9000004"],
    ]}))
    report = report_for(world)
    removed = [i for i in report["watchlist"]["plex_to_simkl"]["items"] if i.get("action") == "remove"]
    assert [i["title"] for i in removed] == ["anidb://4242"]
    assert "None: removed" not in preview.format_summary(report)


def test_unwritable_report_folder_gives_a_clean_error(world, capsys, tmp_path):
    if os.geteuid() == 0:
        pytest.skip("root can write to a read-only folder")
    folder = tmp_path / "ro"
    folder.mkdir()
    target = folder / "report.json"
    target.write_text('{"old": true}\n')
    folder.chmod(0o555)
    try:
        with pytest.raises(SystemExit) as stop:
            cli.main(["--dry-run", "--report-json", str(target)])
        assert stop.value.code == 2
        assert "cannot write the report" in capsys.readouterr().err
        assert target.read_text() == '{"old": true}\n'
    finally:
        folder.chmod(0o755)
