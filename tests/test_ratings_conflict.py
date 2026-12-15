"""Which side wins when the Plex and Simkl ratings for a title differ.

Only matters in the bidirectional ratings mode. Default: Simkl wins. All titles
here are made up.
"""

import json
import os
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock

_TMP = tempfile.mkdtemp(prefix="simklarr_ratings_conflict_")
os.environ.setdefault("SIMKLARR_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("SIMKLARR_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["SIMKLARR_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["SIMKLARR_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

import app  # noqa: E402
import plex_utils  # noqa: E402
import simkl_utils as su  # noqa: E402

ENV = "SIMKLARR_RATINGS_CONFLICT_WINNER"
LEGACY_ENV = "PLEXYTRACK_RATINGS_CONFLICT_WINNER"


def _plex_item(key, title, kind, guid, rating):
    return SimpleNamespace(
        ratingKey=key, title=title, year=2020, type=kind, guid=guid,
        guids=[SimpleNamespace(id=guid)], userRating=rating, rate=MagicMock(),
    )


@pytest.fixture
def world(monkeypatch):
    """Plex has A (4, Simkl says 8), B (6, only Plex) and C (unrated, Simkl says 7).
    Simkl also has an anime D (10) that Plex does not rate."""
    a = _plex_item(1, "Moonfall Harbor", "movie", "imdb://tt9000001", 4.0)
    b = _plex_item(2, "Quiet Engines", "movie", "imdb://tt9000002", 6.0)
    c = _plex_item(3, "Paper Kites", "movie", "imdb://tt9000003", None)
    d = _plex_item(4, "Paper Lanterns", "show", "tvdb://8201", None)
    items = {1: a, 2: b, 3: c, 4: d}
    w = SimpleNamespace(a=a, b=b, c=c, d=d, posts=[], gets=0, simkl_error=None, post_error=None)
    w.items = items

    section = SimpleNamespace(key=1, title="Films", type="movie")
    show_section = SimpleNamespace(key=2, title="Shows", type="show")
    plex = MagicMock()
    plex.library.sections.return_value = [section, show_section]
    plex.fetchItem.side_effect = lambda key: items[key]
    w.plex = plex
    w.cached = {"1": {"1": 4.0, "2": 6.0}, "2": {}}
    monkeypatch.setattr(plex_utils, "get_cached_ratings", lambda p: w.cached)

    library = {
        "imdb://tt9000001": a, "imdb://tt9000002": b, "imdb://tt9000003": c,
        "anidb://66001": d,
    }
    w.library = library
    monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: library.get(g))
    monkeypatch.setattr(su, "refresh_guid_index", lambda p: library)

    simkl_rows = {
        "movies": [
            {"user_rating": 8, "status": "completed", "movie": {"title": "Moonfall Harbor", "ids": {"imdb": "tt9000001"}}},
            {"user_rating": 7, "status": "completed", "movie": {"title": "Paper Kites", "ids": {"imdb": "tt9000003"}}},
        ],
        "shows": [],
        "anime": [
            {"user_rating": 10, "status": "completed", "show": {"title": "Paper Lanterns", "ids": {"mal": "77001", "anidb": "66001"}}},
        ],
    }

    w.rows = simkl_rows

    def fake_request(method, endpoint, headers, **kwargs):
        resp = MagicMock(content=b"{}")
        if method == "GET":
            w.gets += 1
            if w.simkl_error:
                raise w.simkl_error
            resp.json.return_value = simkl_rows
        else:
            if w.post_error:
                raise w.post_error
            w.posts.append(kwargs["json"])
            resp.json.return_value = {}
        return resp

    monkeypatch.setattr(su, "simkl_request", fake_request)
    return w


def _pushed_ids(world):
    return sorted(m["ids"]["imdb"] for p in world.posts for m in p.get("movies", []))


class TestSimklWins:
    def test_a_conflict_is_not_pushed_and_simkl_rating_goes_to_plex(self, world):
        su.sync_ratings_both(world.plex, {}, "simkl")

        assert "tt9000001" not in _pushed_ids(world)
        world.a.rate.assert_called_once_with(8.0)

    def test_a_title_rated_only_on_plex_is_pushed(self, world):
        su.sync_ratings_both(world.plex, {}, "simkl")

        assert _pushed_ids(world) == ["tt9000002"]
        world.b.rate.assert_not_called()

    def test_titles_rated_only_on_simkl_reach_plex_including_anime(self, world):
        su.sync_ratings_both(world.plex, {}, "simkl")

        world.c.rate.assert_called_once_with(7.0)
        world.d.rate.assert_called_once_with(10.0)

    def test_a_failed_simkl_read_pushes_and_rates_nothing(self, world):
        world.simkl_error = RuntimeError("down")

        su.sync_ratings_both(world.plex, {}, "simkl")

        assert world.posts == []
        for item in (world.a, world.b, world.c, world.d):
            item.rate.assert_not_called()

    def test_ratings_that_already_match_are_not_rewritten(self, world):
        world.a.userRating = 8.0

        su.sync_ratings_both(world.plex, {}, "simkl")

        world.a.rate.assert_not_called()


class TestMatchingIsNotTooNarrow:
    def test_an_anime_movie_is_matched_as_a_movie(self, world):
        film = _plex_item(5, "Lantern Film", "movie", "imdb://tt9300001", 3.0)
        world.items[5] = film
        world.library["imdb://tt9300001"] = film
        world.cached["1"]["5"] = 3.0
        world.rows["anime"].append(
            {"anime_type": "movie", "user_rating": 9, "show": {"title": "Lantern Film", "ids": {"imdb": "tt9300001"}}}
        )

        su.sync_ratings_both(world.plex, {}, "simkl")

        assert "tt9300001" not in _pushed_ids(world)
        film.rate.assert_called_once_with(9.0)

    def test_an_id_that_is_only_in_the_primary_guid_still_counts(self, world):
        solo = _plex_item(6, "Salt Lines", "movie", "imdb://tt9400001", 5.0)
        solo.guids = []
        world.items[6] = solo
        world.library["imdb://tt9400001"] = solo
        world.cached["1"]["6"] = 5.0
        world.rows["movies"].append(
            {"user_rating": 8, "movie": {"title": "Salt Lines", "ids": {"imdb": "tt9400001"}}}
        )

        su.sync_ratings_both(world.plex, {}, "simkl")

        assert "tt9400001" not in _pushed_ids(world)
        solo.rate.assert_called_once_with(8.0)

    def test_a_simkl_rating_is_applied_through_any_shared_id(self, world):
        show = _plex_item(7, "River Atlas", "show", "tvdb://8501", 2.0)
        world.library["tvdb://8501"] = show
        world.rows["shows"].append(
            {"user_rating": 9, "show": {"title": "River Atlas", "ids": {"imdb": "tt9500001", "tvdb": "8501"}}}
        )

        su.sync_ratings_both(world.plex, {}, "simkl")

        show.rate.assert_called_once_with(9.0)

    def test_an_id_shared_with_a_title_of_the_other_type_is_not_rated(self, world):
        other = _plex_item(8, "Glass Orchard", "show", "tmdb://5501", None)
        world.library["tmdb://5501"] = other
        world.rows["movies"].append(
            {"user_rating": 9, "movie": {"title": "Salt Lines", "ids": {"tmdb": "5501"}}}
        )

        su.sync_ratings_both(world.plex, {}, "simkl")

        other.rate.assert_not_called()


class TestConflictCheckIsTypeAware:
    """A movie and a show can share an id value. They are different titles."""

    # The shared id sits in the Plex guids list next to an imdb guid, or only in the primary guid.
    @pytest.fixture(params=["guids", "primary"])
    def shape(self, request):
        return request.param

    def _push(self, world, shape, plex_kind, simkl_list, simkl_key):
        ids = {"tmdb": "5501"}
        item = _plex_item(9, "Salt Lines", plex_kind, "tmdb://5501", 4.0)
        if shape == "primary":
            item.guids = []
        else:  # the preferred guid is an imdb one Simkl does not have
            item.guids.insert(0, SimpleNamespace(id="imdb://tt9500001"))
        world.items[9] = item
        world.cached = {"1": {"9": 4.0}, "2": {}} if plex_kind == "movie" else {"1": {}, "2": {"9": 4.0}}
        for rows in world.rows.values():
            rows.clear()
        world.rows[simkl_list].append(
            {"user_rating": 8, "status": "completed", simkl_key: {"title": "Other Title", "ids": ids}}
        )
        su.sync_ratings_both(world.plex, {}, "simkl")
        return [p for p in world.posts if p.get("movies") or p.get("shows")]

    def test_a_show_is_pushed_when_simkl_rates_a_movie_with_the_same_id(self, world, shape):
        pushed = self._push(world, shape, "show", "movies", "movie")

        assert [s["rating"] for p in pushed for s in p.get("shows", [])] == [4]

    def test_a_movie_is_pushed_when_simkl_rates_a_show_with_the_same_id(self, world, shape):
        pushed = self._push(world, shape, "movie", "shows", "show")

        assert [m["rating"] for p in pushed for m in p.get("movies", [])] == [4]

    def test_a_movie_with_a_different_simkl_score_is_still_held_back(self, world, shape):
        pushed = self._push(world, shape, "movie", "movies", "movie")

        assert pushed == []


class TestAFailedPushDoesNotBlockTheImport:
    @pytest.mark.parametrize("winner", ["simkl", "plex"])
    def test_simkl_ratings_still_reach_plex(self, world, winner):
        world.post_error = RuntimeError("push failed")

        su.sync_ratings_both(world.plex, {}, winner)

        world.c.rate.assert_called_once_with(7.0)


class TestPlexWins:
    def test_a_conflict_is_pushed_and_plex_is_not_overwritten(self, world):
        su.sync_ratings_both(world.plex, {}, "plex")

        assert _pushed_ids(world) == ["tt9000001", "tt9000002"]
        world.a.rate.assert_not_called()

    def test_titles_rated_only_on_simkl_reach_plex(self, world):
        su.sync_ratings_both(world.plex, {}, "plex")

        world.c.rate.assert_called_once_with(7.0)
        world.d.rate.assert_called_once_with(10.0)

    def test_simkl_is_not_read_when_nothing_changed_there(self, world):
        su.sync_ratings_both(world.plex, {}, "plex", simkl_changed=False)

        assert world.gets == 0
        world.c.rate.assert_not_called()
        assert _pushed_ids(world) == ["tt9000001", "tt9000002"]


class TestOneDirectionIsUnchanged:
    @pytest.fixture(autouse=True)
    def _first_import_done(self, monkeypatch):
        monkeypatch.setattr(app, "ratings_import_pending", lambda: False)

    def _run(self, monkeypatch, direction, owner=True, changed=True):
        calls = []
        monkeypatch.setattr(app, "SYNC_RATINGS", True)
        monkeypatch.setattr(app, "RATINGS_SYNC_DIRECTION", direction)
        monkeypatch.setattr(app, "sync_simkl_ratings", lambda *a, **k: calls.append("push"))
        monkeypatch.setattr(app, "apply_simkl_ratings", lambda *a, **k: calls.append(("apply", k)))
        monkeypatch.setattr(app, "sync_ratings_both", lambda *a, **k: calls.append("both"))
        monkeypatch.setattr(app, "has_simkl_category_changed", lambda key, acts: (changed, None))
        app._sync_ratings(MagicMock(), {}, {"is_owner": owner}, {})
        return calls

    def test_plex_to_simkl_only_pushes(self, monkeypatch):
        assert self._run(monkeypatch, app.DIRECTION_PLEX_TO_SERVICE) == ["push"]

    def test_simkl_to_plex_only_applies_and_ignores_the_setting(self, monkeypatch):
        monkeypatch.setattr(app, "RATINGS_CONFLICT_WINNER", "plex")
        calls = self._run(monkeypatch, app.DIRECTION_SERVICE_TO_PLEX)
        assert calls == [("apply", {})]

    def test_simkl_to_plex_skips_when_nothing_changed(self, monkeypatch):
        assert self._run(monkeypatch, app.DIRECTION_SERVICE_TO_PLEX, changed=False) == []

    def test_both_uses_the_conflict_setting(self, monkeypatch):
        monkeypatch.setattr(app, "RATINGS_CONFLICT_WINNER", "plex")
        seen = []
        monkeypatch.setattr(app, "sync_ratings_both", lambda plex, headers, winner, **k: seen.append((winner, k)))
        monkeypatch.setattr(app, "has_simkl_category_changed", lambda key, acts: (False, None))
        monkeypatch.setattr(app, "SYNC_RATINGS", True)
        monkeypatch.setattr(app, "RATINGS_SYNC_DIRECTION", app.DIRECTION_BOTH)

        app._sync_ratings(MagicMock(), {}, {"is_owner": True}, {})

        assert seen == [("plex", {"simkl_changed": False})]

    def test_both_forces_the_first_import_even_when_nothing_changed(self, monkeypatch):
        seen = []
        monkeypatch.setattr(app, "ratings_import_pending", lambda: True)
        monkeypatch.setattr(app, "sync_ratings_both", lambda plex, headers, winner, **k: seen.append(k))
        monkeypatch.setattr(app, "has_simkl_category_changed", lambda key, acts: (False, None))
        monkeypatch.setattr(app, "SYNC_RATINGS", True)
        monkeypatch.setattr(app, "RATINGS_SYNC_DIRECTION", app.DIRECTION_BOTH)

        app._sync_ratings(MagicMock(), {}, {"is_owner": True}, {})

        assert seen == [{"simkl_changed": True}]

    def test_both_for_a_managed_user_still_only_pushes(self, monkeypatch):
        assert self._run(monkeypatch, app.DIRECTION_BOTH, owner=False) == ["push"]


class TestSetting:
    def _load(self, monkeypatch, tmp_path, data, start="simkl"):
        settings = tmp_path / "settings.json"
        settings.write_text(json.dumps(data))
        monkeypatch.setattr(app, "SETTINGS_FILE", str(settings))
        monkeypatch.setattr(app, "RATINGS_CONFLICT_WINNER", start)
        app.load_settings()
        return settings

    @pytest.fixture(autouse=True)
    def _clean_env(self, monkeypatch):
        monkeypatch.delenv(ENV, raising=False)
        monkeypatch.delenv(LEGACY_ENV, raising=False)

    def test_default_is_simkl(self):
        assert app.RATINGS_CONFLICT_WINNER == "simkl"

    def test_an_old_settings_file_without_the_key_loads_with_the_default(self, monkeypatch, tmp_path):
        self._load(monkeypatch, tmp_path, {"minutes": 30, "ratings": True, "ratings_direction": "both"})

        assert app.RATINGS_CONFLICT_WINNER == "simkl"
        assert app.SYNC_INTERVAL_MINUTES == 30
        assert app.RATINGS_SYNC_DIRECTION == "both"

    def test_the_file_value_is_used_without_the_env_var(self, monkeypatch, tmp_path):
        self._load(monkeypatch, tmp_path, {"ratings_conflict_winner": "plex"})
        assert app.RATINGS_CONFLICT_WINNER == "plex"

    def test_env_wins_over_the_file(self, monkeypatch, tmp_path):
        monkeypatch.setenv(ENV, "plex")
        self._load(monkeypatch, tmp_path, {"ratings_conflict_winner": "simkl"})
        assert app.RATINGS_CONFLICT_WINNER == "plex"

    def test_the_old_prefix_works_as_a_fallback(self, monkeypatch, tmp_path):
        monkeypatch.setenv(LEGACY_ENV, "plex")
        self._load(monkeypatch, tmp_path, {})
        assert app.RATINGS_CONFLICT_WINNER == "plex"

    @pytest.mark.parametrize("raw", ["both", "", None, 1, [], "Plex wins"])
    def test_an_invalid_file_value_keeps_the_default(self, monkeypatch, tmp_path, raw):
        self._load(monkeypatch, tmp_path, {"ratings_conflict_winner": raw})
        assert app.RATINGS_CONFLICT_WINNER == "simkl"

    def test_the_value_is_case_insensitive(self, monkeypatch, tmp_path):
        self._load(monkeypatch, tmp_path, {"ratings_conflict_winner": " Plex "})
        assert app.RATINGS_CONFLICT_WINNER == "plex"

    def test_an_invalid_env_value_means_the_default(self, monkeypatch, tmp_path):
        monkeypatch.setenv(ENV, "banana")
        self._load(monkeypatch, tmp_path, {"ratings_conflict_winner": "plex"})
        assert app.RATINGS_CONFLICT_WINNER == "simkl"

    @pytest.mark.parametrize("env", [ENV, LEGACY_ENV])
    def test_an_invalid_env_value_is_logged(self, monkeypatch, tmp_path, caplog, env):
        monkeypatch.setenv(env, "banana")

        with caplog.at_level("WARNING"):
            self._load(monkeypatch, tmp_path, {})

        assert any("banana" in r.getMessage() and "simkl" in r.getMessage() for r in caplog.records)

    def test_an_invalid_file_value_is_logged(self, monkeypatch, tmp_path, caplog):
        with caplog.at_level("WARNING"):
            self._load(monkeypatch, tmp_path, {"ratings_conflict_winner": "banana"})

        assert any("banana" in r.getMessage() for r in caplog.records)

    @pytest.mark.parametrize("data", [{}, {"ratings_conflict_winner": "plex"}, {"ratings_conflict_winner": " Simkl "}])
    def test_a_valid_or_missing_value_is_not_logged(self, monkeypatch, tmp_path, caplog, data):
        with caplog.at_level("WARNING"):
            self._load(monkeypatch, tmp_path, data)

        assert not [r for r in caplog.records if "ratings_conflict_winner" in r.getMessage().lower() or "CONFLICT_WINNER" in r.getMessage()]

    def test_a_ui_save_writes_the_value_without_the_env_var(self, monkeypatch, tmp_path):
        settings = self._load(monkeypatch, tmp_path, {"ratings_conflict_winner": "plex"})

        app.save_settings()

        assert json.loads(settings.read_text())["ratings_conflict_winner"] == "plex"

    def test_a_ui_save_does_not_write_the_env_value(self, monkeypatch, tmp_path):
        monkeypatch.setenv(ENV, "plex")
        settings = self._load(monkeypatch, tmp_path, {})

        app.save_settings()

        assert "ratings_conflict_winner" not in json.loads(settings.read_text())


class TestFirstImportMarker:
    @pytest.fixture
    def marks(self, monkeypatch):
        marks = []
        monkeypatch.setattr(su, "mark_ratings_imported", lambda: marks.append(1))
        monkeypatch.setattr(su, "_push_ratings", lambda *a, **k: None)
        return marks

    @pytest.mark.parametrize("winner", ["simkl", "plex"])
    def test_a_finished_import_marks_it(self, monkeypatch, marks, winner):
        monkeypatch.setattr(su, "fetch_simkl_ratings", lambda *a, **k: [])
        monkeypatch.setattr(su, "apply_simkl_ratings", lambda *a, **k: True)

        su.sync_ratings_both(MagicMock(), {}, winner)

        assert marks == [1]

    @pytest.mark.parametrize("winner", ["simkl", "plex"])
    def test_a_failed_import_does_not(self, monkeypatch, marks, winner):
        monkeypatch.setattr(su, "fetch_simkl_ratings", lambda *a, **k: [])
        monkeypatch.setattr(su, "apply_simkl_ratings", lambda *a, **k: False)

        su.sync_ratings_both(MagicMock(), {}, winner)

        assert marks == []

    def test_an_unreadable_simkl_does_not_when_simkl_wins(self, monkeypatch, marks):
        def boom(*a, **k):
            raise RuntimeError("down")

        monkeypatch.setattr(su, "fetch_simkl_ratings", boom)

        su.sync_ratings_both(MagicMock(), {}, "simkl")

        assert marks == []
