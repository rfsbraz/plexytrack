"""The first run after the ratings import fix does a full import.

0.6.0 saved the rated_at snapshot on every run, including runs that imported
nothing because it parsed no ratings. Without a marker the delta check would
skip the import until a new Simkl rating appears.
"""

import json
import os
import sys
import tempfile
from unittest.mock import MagicMock

_TMP = tempfile.mkdtemp(prefix="simklarr_first_import_")
os.environ.setdefault("SIMKLARR_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("SIMKLARR_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["SIMKLARR_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["SIMKLARR_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

import app  # noqa: E402
import simkl_utils as su  # noqa: E402

ACTIVITIES = {
    "all": "2026-12-01T10:00:00Z",
    "movies": {"rated_at": "2026-11-01T10:00:00Z"},
    "tv_shows": {"rated_at": "2026-11-02T10:00:00Z"},
    "anime": {"rated_at": "2026-11-03T10:00:00Z"},
}


@pytest.fixture
def world(monkeypatch, tmp_path):
    activities = tmp_path / "simkl_activities.json"
    marker = tmp_path / "simkl_ratings_import.json"
    monkeypatch.setattr(su, "ACTIVITIES_FILE", str(activities))
    monkeypatch.setattr(su, "RATINGS_IMPORT_FILE", str(marker))
    # What 0.6.0 left behind: the snapshot matches Simkl, no marker.
    activities.write_text(json.dumps(ACTIVITIES))
    calls = []
    result = {"ok": True}
    monkeypatch.setattr(app, "apply_simkl_ratings", lambda *a, **k: calls.append(1) or result["ok"])
    return calls, result, marker


def _run(activities=ACTIVITIES):
    app._import_simkl_ratings(MagicMock(), {}, activities)
    su.update_saved_activities(activities)  # every sync saves the snapshot at its end


def test_the_first_run_after_the_fix_imports_everything_then_runs_are_deltas(world):
    calls, _, _ = world

    _run()
    assert len(calls) == 1  # full import although rated_at did not move

    _run()
    assert len(calls) == 1  # back to deltas


def test_a_new_rating_still_triggers_an_import_after_the_first_one(world):
    calls, _, _ = world
    _run()

    newer = json.loads(json.dumps(ACTIVITIES))
    newer["movies"]["rated_at"] = "2026-12-02T10:00:00Z"
    _run(newer)

    assert len(calls) == 2


def test_a_failed_import_is_tried_again_on_the_next_run(world):
    calls, result, _ = world
    result["ok"] = False

    _run()
    _run()
    assert len(calls) == 2

    result["ok"] = True
    _run()
    _run()
    assert len(calls) == 3


def test_the_marker_is_written_only_after_a_successful_import(world):
    _, result, marker = world
    result["ok"] = False
    _run()
    assert not marker.exists()

    result["ok"] = True
    _run()
    assert json.loads(marker.read_text())["version"] == su.RATINGS_IMPORT_VERSION


def test_an_older_marker_version_imports_again(world):
    calls, _, marker = world
    marker.write_text(json.dumps({"version": su.RATINGS_IMPORT_VERSION - 1}))

    _run()

    assert len(calls) == 1


def test_a_corrupt_marker_means_import(world):
    calls, _, marker = world
    marker.write_text("{not json")

    _run()

    assert len(calls) == 1


class FakeSection:
    type = "movie"

    def __init__(self, items=None, error=None):
        self._items, self._error = items or [], error

    def all(self):
        if self._error:
            raise self._error
        return self._items


class FakePlex:
    """A Plex server whose library listing works, comes back empty or raises."""

    _count = 0

    def __init__(self, sections=None, error=None):
        FakePlex._count += 1
        self.machineIdentifier = f"fake-plex-{FakePlex._count}"
        self._sections, self._error = sections, error
        self.library = self

    def sections(self):
        if self._error:
            raise self._error
        return self._sections


def _movie(guid="imdb://tt9000001", fail=False):
    item = MagicMock(guid=guid, type="movie")
    item.guids = []
    if fail:
        item.rate.side_effect = RuntimeError("plex said no")
    return item


@pytest.fixture
def simkl_has_one_rating(monkeypatch):
    rows = [{"type": "movie", "ids": {"imdb": "tt9000001"}, "rating": 8}]
    monkeypatch.setattr(su, "fetch_simkl_ratings", lambda headers, strict=False: rows)


def _import_with(plex):
    app._import_simkl_ratings(plex, {}, ACTIVITIES)


class TestPlexFailuresDoNotMarkTheImportDone:
    def test_an_unreadable_library_leaves_the_import_pending(self, world, simkl_has_one_rating, monkeypatch):
        monkeypatch.setattr(app, "apply_simkl_ratings", su.apply_simkl_ratings)
        _, _, marker = world

        _import_with(FakePlex(error=RuntimeError("plex is down")))

        assert not marker.exists()
        assert su.ratings_import_pending()

    def test_a_library_that_lists_no_sections_leaves_the_import_pending(self, world, simkl_has_one_rating, monkeypatch):
        monkeypatch.setattr(app, "apply_simkl_ratings", su.apply_simkl_ratings)
        _, _, marker = world

        _import_with(FakePlex(sections=[]))

        assert not marker.exists()

    def test_a_section_that_cannot_be_read_leaves_the_import_pending(self, world, simkl_has_one_rating, monkeypatch):
        monkeypatch.setattr(app, "apply_simkl_ratings", su.apply_simkl_ratings)
        _, _, marker = world
        sections = [FakeSection([_movie()]), FakeSection(error=RuntimeError("timeout"))]

        _import_with(FakePlex(sections=sections))

        assert not marker.exists()

    def test_a_rate_call_that_raises_leaves_the_import_pending(self, world, simkl_has_one_rating, monkeypatch):
        monkeypatch.setattr(app, "apply_simkl_ratings", su.apply_simkl_ratings)
        _, _, marker = world

        _import_with(FakePlex(sections=[FakeSection([_movie(fail=True)])]))

        assert not marker.exists()

    def test_a_healthy_plex_marks_the_import_done(self, world, simkl_has_one_rating, monkeypatch):
        monkeypatch.setattr(app, "apply_simkl_ratings", su.apply_simkl_ratings)
        _, _, marker = world
        movie = _movie()

        _import_with(FakePlex(sections=[FakeSection([movie])]))

        movie.rate.assert_called_once_with(8.0)
        assert json.loads(marker.read_text())["version"] == su.RATINGS_IMPORT_VERSION

    def test_a_failed_rate_does_not_stop_the_other_ratings(self, simkl_has_one_rating, monkeypatch):
        monkeypatch.setattr(
            su,
            "fetch_simkl_ratings",
            lambda headers, strict=False: [
                {"type": "movie", "ids": {"imdb": "tt9000001"}, "rating": 8},
                {"type": "movie", "ids": {"imdb": "tt9000002"}, "rating": 6},
            ],
        )
        bad, good = _movie(fail=True), _movie("imdb://tt9000002")

        assert su.apply_simkl_ratings(FakePlex(sections=[FakeSection([bad, good])]), {}) is False

        good.rate.assert_called_once_with(6.0)
