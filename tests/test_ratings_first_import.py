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
