"""validate and the dry run never write, whatever code they reach.

The guards sit at the HTTP adapter and at the file-write layer (see nowrite_harness.py), not at
the call sites, so a write helper added later is caught too. The real CLI runs in a subprocess
against a fake Plex, plex.tv and Simkl, with fictional titles.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).with_name("nowrite_harness.py")
PLEX_TOKEN, SIMKL_TOKEN = "guard-plex-token", "guard-simkl-token"


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "state").mkdir()
    (tmp_path / "home").mkdir()
    config = tmp_path / "config"
    (config / "settings.json").write_text(json.dumps({
        "watched": True, "ratings": True, "watchlists": True, "history_direction": "both",
        "ratings_direction": "both", "watchlists_direction": "both",
    }))
    (config / "provider.json").write_text(json.dumps({"provider": "simkl"}))
    (config / "selected_user.json").write_text(json.dumps({"id": 1, "username": "owner", "is_owner": True, "role": "owner"}))
    (config / "auth.json").write_text(json.dumps({
        "plex": {"token": PLEX_TOKEN, "baseurl": "http://plex.local:32400"},
        "simkl": {"access_token": SIMKL_TOKEN, "refresh_token": None, "expires_at": None},
    }))
    (tmp_path / "state" / "state.json").write_text("{}")
    return tmp_path


def run(root, mode, *argv, allow="-"):
    env = {
        "PATH": "/usr/bin:/bin", "HOME": str(root / "home"), "SIMKLARR_CONFIG_DIR": str(root / "config"),
        "SIMKLARR_STATE_DIR": str(root / "state"), "SIMKL_CLIENT_ID": "guard-client-id",
        "SIMKL_ACCESS_TOKEN": SIMKL_TOKEN,
    }
    done = subprocess.run([sys.executable, str(HARNESS), str(root), mode, allow, *argv],
                          capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert PLEX_TOKEN not in done.stdout + done.stderr and SIMKL_TOKEN not in done.stdout + done.stderr
    return result


def test_the_guards_catch_a_post_a_delete_a_file_write_a_rename_and_a_socket(root):
    result = run(root, "ok", "--selftest")
    kinds = " | ".join(result["violations"])
    for expected in ("http POST", "http DELETE", "open", "os.replace", "socket"):
        assert expected in kinds, kinds
    assert result["changed"] == [], "the guards must stop the write, not only record it"


@pytest.mark.parametrize("mode", ["ok", "plextv500", "simkl500mid"])
@pytest.mark.parametrize("argv", [
    ["--validate"], ["--validate", "--offline"], ["--validate", "--json"],
    ["--dry-run"], ["--dry-run", "--report-json", "-"],
])
def test_validate_and_dry_run_make_no_write_of_any_kind(root, mode, argv):
    result = run(root, mode, *argv)
    assert result["violations"] == []
    assert result["changed"] == []
    assert all(method in ("GET", "HEAD") for method, _ in result["requests"])


def test_the_dry_run_reaches_every_section_in_the_fake_world(root):
    """The fake world has something to write in history, ratings and the watchlist, so the guards are exercised."""
    result = run(root, "ok", "--dry-run", "--report-json", "-")
    assert result["rc"] == 0
    report = json.loads(result["stdout"])
    assert report["errors"] == []
    for section in ("history", "ratings", "watchlist"):
        assert sum(report["summary"][section].values()) > 0, section
    assert result["violations"] == []


def test_report_json_path_is_the_only_file_the_dry_run_may_write(root):
    target = root / "report.json"
    result = run(root, "ok", "--dry-run", "--report-json", str(target), allow=str(target))
    assert result["rc"] == 0 and result["violations"] == [] and result["changed"] == []
    assert json.loads(target.read_text())["dry_run"] is True
    other = root / "config" / "report.json"
    result = run(root, "ok", "--dry-run", "--report-json", str(other))
    assert result["violations"] and not other.exists()


@pytest.mark.parametrize("argv", [["--validate"], ["--dry-run", "--report-json", "-"]])
def test_a_plex_tv_outage_fails_both_commands_end_to_end(root, argv):
    result = run(root, "plextv500", *argv)
    assert result["rc"] == 1
    assert "plex.tv" in result["stdout"]
    assert result["violations"] == [] and result["changed"] == []
