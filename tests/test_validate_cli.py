"""python -m simklarr --validate checks a setup and never syncs or writes."""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, call

import pytest
import requests

import app
import plex_utils
import simkl_auth
import simkl_utils
from simklarr import cli, validate as v

ROOT = Path(__file__).resolve().parents[1]
PLEX_TOKEN = "plex-secret-token-123"
SIMKL_TOKEN = "simkl-secret-token-456"


@pytest.fixture
def home(tmp_path, monkeypatch):
    cfg, state = tmp_path / "config", tmp_path / "state"
    cfg.mkdir()
    state.mkdir()
    for name in list(os.environ):
        if name.startswith(("SIMKLARR_", "PLEXYTRACK_", "PLEX_", "SIMKL_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SIMKLARR_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("SIMKLARR_STATE_DIR", str(state))
    monkeypatch.setattr(os.path, "ismount", lambda path: True)
    return cfg


def put(cfg, name, data):
    (cfg / name).write_text(data if isinstance(data, str) else json.dumps(data))


def healthy(cfg, simkl=None):
    put(cfg, "settings.json", {"minutes": 30, "watchlists": True})
    put(cfg, "provider.json", {"provider": "simkl"})
    put(cfg, "selected_user.json", {"id": 1, "username": "owner", "is_owner": True, "role": "owner"})
    put(cfg, "auth.json", {
        "plex": {"token": PLEX_TOKEN, "baseurl": "http://plex.example:32400"},
        "simkl": simkl or {"access_token": SIMKL_TOKEN, "refresh_token": None, "expires_at": None},
    })


class FakeSimkl:
    def __init__(self, status=200):
        self.status, self.calls = status, []

    def __call__(self, method, endpoint, headers, **kwargs):
        self.calls.append((method, endpoint))
        if self.status != 200:
            resp = requests.Response()
            resp.status_code = self.status
            raise requests.HTTPError(f"{self.status} error", response=resp)
        return MagicMock(content=b"{}", json=lambda: {})


@pytest.fixture
def net(monkeypatch):
    """Mocked Plex and Simkl. The Plex server only answers account(); any other call fails."""
    server = MagicMock(spec_set=["account"])
    monkeypatch.setattr(v, "PlexServer", lambda *a, **k: server)
    simkl = FakeSimkl()
    monkeypatch.setattr(v, "simkl_request", simkl)
    plextv = MagicMock(return_value=SimpleNamespace(id=1))
    monkeypatch.setattr(v, "MyPlexAccount", plextv)
    monkeypatch.setenv("SIMKL_CLIENT_ID", "client-id")
    return SimpleNamespace(server=server, simkl=simkl, plextv=plextv)


def levels(report):
    return {c["path"]: c["level"] for c in report["checks"] if c["level"] != "ok"}


def run_json(capsys, *args):
    code = cli.main(["--validate", "--json", *args])
    return code, json.loads(capsys.readouterr().out)


def test_a_healthy_setup_passes(home, net, capsys):
    healthy(home)
    code, report = run_json(capsys)
    assert code == 0
    assert report["ok"] is True
    assert levels(report) == {}
    assert net.simkl.calls == [("GET", "/sync/activities")]


def test_no_files_and_no_env_reports_every_missing_piece(home, net, capsys, monkeypatch):
    net.server.account.side_effect = AssertionError("must not connect without credentials")
    monkeypatch.delenv("SIMKL_CLIENT_ID")
    code, report = run_json(capsys)
    assert code == 1
    found = levels(report)
    for path in ("provider.provider", "selected_user", "plex.token", "plex.baseurl", "simkl.client_id", "simkl.access_token"):
        assert found[path] == "error", path
    assert "connectivity.plex" not in found and net.simkl.calls == []


def test_settings_errors_are_reported_by_field_path(home, net, capsys):
    healthy(home)
    put(home, "settings.json", {"minutes": "soon", "history_direction": "up", "watchlits": True})
    code, report = run_json(capsys)
    assert code == 1
    assert levels(report) == {
        "settings.minutes": "error",
        "settings.history_direction": "error",
        "settings.watchlits": "warning",
    }


def test_unparsable_settings_file_is_an_error_the_app_would_hide(home, net, capsys):
    healthy(home)
    put(home, "settings.json", "{not json")
    code, report = run_json(capsys)
    assert code == 1 and levels(report)["settings"] == "error"


def test_env_errors_are_reported_by_variable_name(home, net, capsys, monkeypatch):
    healthy(home)
    monkeypatch.setenv("PLEXYTRACK_HSTS_MAX_AGE", "forever")
    monkeypatch.setenv("SIMKLARR_LOG_LEVEL", "loud")
    monkeypatch.setenv("SIMKLARR_WEBHOK_TOKEN", "x")
    code, report = run_json(capsys)
    assert code == 1
    assert levels(report) == {
        "env.PLEXYTRACK_HSTS_MAX_AGE": "error",
        "env.SIMKLARR_LOG_LEVEL": "error",
        "env.SIMKLARR_WEBHOK_TOKEN": "warning",
    }


def test_credentials_from_env_vars_count(home, net, capsys, monkeypatch):
    healthy(home)
    put(home, "auth.json", {"simkl": {"access_token": SIMKL_TOKEN}})
    monkeypatch.setenv("PLEX_BASEURL", "plex.example:32400")
    monkeypatch.setenv("PLEX_TOKEN", PLEX_TOKEN)
    code, report = run_json(capsys)
    assert code == 0 and levels(report) == {}


def test_legacy_config_dir_env_is_honoured(home, net, capsys, monkeypatch, tmp_path):
    healthy(home)
    monkeypatch.delenv("SIMKLARR_CONFIG_DIR")
    monkeypatch.setenv("PLEXYTRACK_CONFIG_DIR", str(home))
    code, report = run_json(capsys)
    assert code == 0 and levels(report) == {}


def test_a_missing_or_unwritable_directory_is_an_error(home, net, capsys, monkeypatch):
    healthy(home)
    monkeypatch.setenv("SIMKLARR_STATE_DIR", str(home / "nope"))
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"state_dir": "error"}


def test_a_directory_that_is_not_a_mount_is_an_error(home, net, capsys, monkeypatch):
    healthy(home)
    monkeypatch.setattr(os.path, "ismount", lambda path: False)
    code, report = run_json(capsys)
    assert code == 1 and set(levels(report)) == {"config_dir", "state_dir"}


def test_provider_none_is_an_error(home, net, capsys):
    healthy(home)
    put(home, "provider.json", {"provider": "none"})
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"provider.provider": "error"}


# --- token state -------------------------------------------------------------


def v2(expires_in, refresh="rt"):
    return {
        "access_token": SIMKL_TOKEN, "refresh_token": refresh,
        "expires_at": int(time.time()) + expires_in, "auth_version": 2, "client_id": "v2-id",
    }


def test_v2_token_with_time_left_is_ok(home, net, capsys):
    healthy(home, v2(3 * 86400))
    code, report = run_json(capsys)
    assert code == 0 and levels(report) == {}
    assert "V2" in next(c for c in report["checks"] if c["path"] == "simkl.token")["message"]


def test_v2_token_due_for_refresh_is_a_warning_and_is_not_refreshed(home, net, capsys, monkeypatch):
    healthy(home, v2(3600))
    monkeypatch.setenv("SIMKL_V2_CLIENT_ID", "v2-id")
    monkeypatch.setenv("SIMKL_V2_CLIENT_SECRET", "s")
    monkeypatch.setattr(simkl_auth, "refresh_tokens", lambda *a, **k: pytest.fail("refreshed a token"))
    code, report = run_json(capsys)
    assert code == 0 and levels(report) == {"simkl.token": "warning"}


def test_refresh_due_without_the_v2_secret_is_an_error(home, net, capsys):
    healthy(home, v2(3600))
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"simkl.token": "error"}


def test_expired_v2_token_without_a_refresh_token_is_an_error(home, net, capsys):
    healthy(home, v2(-100, refresh=None))
    code, report = run_json(capsys)
    assert code == 1 and levels(report)["simkl.token"] == "error"


def test_refresh_needs_the_v2_client_id_the_token_was_issued_to(home, net, capsys, monkeypatch):
    healthy(home, v2(3600))
    monkeypatch.setenv("SIMKL_V2_CLIENT_SECRET", "s")
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"simkl.token": "error"}
    monkeypatch.setenv("SIMKL_V2_CLIENT_ID", "another-app")
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"simkl.token": "error"}


def test_an_unreadable_expiry_is_reported_by_field_path(home, net, capsys):
    for bad in ("tomorrow", {"a": 1}, [1]):
        healthy(home, {**v2(3600), "expires_at": bad})
        code, report = run_json(capsys)
        assert code == 1 and levels(report) == {"simkl.expires_at": "error"}, bad


# --- malformed files --------------------------------------------------------------


def test_settings_json_null_is_an_error(home, net, capsys):
    healthy(home)
    put(home, "settings.json", "null")
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"settings": "error"}


@pytest.mark.parametrize("auth, bad", [
    ("[1]", {"auth"}),
    ("{not json", {"auth"}),
    ('{"plex": "bad", "simkl": {"access_token": "t"}}', {"auth.plex", "plex.token", "plex.baseurl"}),
    ('{"plex": {"token": "t", "baseurl": "http://x"}, "simkl": "bad"}', {"auth.simkl", "simkl.access_token"}),
])
def test_malformed_auth_json_is_reported_not_raised(home, net, capsys, auth, bad):
    healthy(home)
    put(home, "auth.json", auth)
    code, report = run_json(capsys)
    assert code == 1
    assert bad <= set(levels(report))


@pytest.mark.parametrize("user", ["true", '{"id": 1}', "[]", '{"username": "x", "role": "managed", "is_owner": false}'])
def test_a_selected_user_the_sync_would_crash_on_is_an_error(home, net, capsys, user):
    healthy(home)
    put(home, "selected_user.json", user)
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"selected_user": "error"}


def test_provider_json_that_is_not_an_object_is_an_error(home, net, capsys):
    healthy(home)
    put(home, "provider.json", "[]")
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"provider.provider": "error"}


# --- connectivity ------------------------------------------------------------


def test_plex_tv_failure_is_an_error(home, net, capsys):
    healthy(home)
    net.plextv.side_effect = requests.HTTPError("500 Server Error")
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"connectivity.plex_tv": "error"}
    assert PLEX_TOKEN not in json.dumps(report)


def test_plex_tv_is_not_checked_offline(home, net, capsys):
    healthy(home)
    net.plextv.side_effect = AssertionError("must not call plex.tv offline")
    code, report = run_json(capsys, "--offline")
    assert code == 0


def test_plex_connection_failure_is_reported_without_the_token(home, net, capsys):
    healthy(home)
    net.server.account.side_effect = Exception(f"cannot reach http://plex.example:32400?X-Plex-Token={PLEX_TOKEN}")
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"connectivity.plex": "error"}
    assert PLEX_TOKEN not in json.dumps(report)


def test_simkl_rejecting_the_token_is_reported(home, net, capsys):
    healthy(home)
    net.simkl.status = 401
    code, report = run_json(capsys)
    assert code == 1 and levels(report) == {"connectivity.simkl": "error"}


def test_offline_skips_the_network_checks(home, net, capsys):
    healthy(home)
    net.simkl.status = 401
    net.server.account.side_effect = AssertionError("offline must not connect")
    code, report = run_json(capsys, "--offline")
    assert code == 0 and net.simkl.calls == []


def test_secrets_never_appear_in_the_output(home, net, capsys):
    healthy(home)
    cli.main(["--validate"])
    out = capsys.readouterr().out
    assert PLEX_TOKEN not in out and SIMKL_TOKEN not in out


def test_text_output_lists_problems_and_exit_code(home, net, capsys):
    healthy(home)
    put(home, "settings.json", {"minutes": 0})
    assert cli.main(["--validate"]) == 1
    out = capsys.readouterr().out
    assert "error" in out and "settings.minutes" in out and "must be at least 1" in out


# --- nothing syncs or writes -------------------------------------------------


def snapshot(*roots):
    seen = {}
    for root in roots:
        for path in sorted(Path(root).rglob("*")):
            seen[str(path)] = (
                hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "dir",
                path.stat().st_mtime_ns,
            )
    return seen


def test_validate_never_syncs_or_writes(home, net, capsys, monkeypatch, tmp_path):
    healthy(home, v2(60))  # a refresh is due, which must not be done
    monkeypatch.setenv("SIMKL_V2_CLIENT_ID", "v2-id")
    monkeypatch.setenv("SIMKL_V2_CLIENT_SECRET", "s")
    state = Path(os.environ["SIMKLARR_STATE_DIR"])
    (state / "state.json").write_text("{}")
    before = snapshot(home, state)

    def forbidden(name):
        def _fail(*a, **k):
            raise AssertionError(f"{name} must not run during --validate")
        return _fail

    for mod, names in (
        (app, ["sync", "_sync_inner", "sync_watchlists_only", "sync_watchlists_job", "save_auth", "save_settings",
               "save_provider", "save_simkl_token", "save_plex_token", "save_selected_user", "load_simkl_tokens",
               "start_scheduler", "startup_init"]),
        (simkl_utils, ["update_simkl", "add_items_to_simkl_list", "sync_simkl_ratings", "sync_watchlist_plex_simkl",
                       "update_saved_activities"]),
        (plex_utils, ["update_plex", "save_last_plex_sync", "save_state"]),
        (simkl_auth, ["refresh_tokens"]),
    ):
        for name in names:
            monkeypatch.setattr(mod, name, forbidden(name))
    monkeypatch.setattr(requests, "post", forbidden("requests.post"))

    code = cli.main(["--validate", "--json"])
    capsys.readouterr()
    assert code in (0, 1)
    assert all(method == "GET" for method, _ in net.simkl.calls)
    assert net.server.method_calls == [call.account()]
    assert snapshot(home, state) == before


# --- the entry point, and nothing changes for existing setups -----------------


def test_without_a_flag_it_prints_help_and_does_nothing(home, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 2
    assert "--validate" in capsys.readouterr().err


def test_python_dash_m_runs_the_validator(tmp_path):
    cfg, state = tmp_path / "c", tmp_path / "s"
    cfg.mkdir()
    state.mkdir()
    env = {k: val for k, val in os.environ.items() if not k.startswith(("SIMKLARR_", "PLEXYTRACK_", "PLEX_", "SIMKL_"))}
    env.update(SIMKLARR_CONFIG_DIR=str(cfg), SIMKLARR_STATE_DIR=str(state))
    out = subprocess.run(
        [sys.executable, "-m", "simklarr", "--validate", "--json", "--offline"],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )
    assert out.returncode == 1
    assert json.loads(out.stdout)["ok"] is False
    assert list(cfg.iterdir()) == [] and list(state.iterdir()) == []


def test_importing_the_app_does_not_load_the_cli():
    code = "import sys, app; print('simklarr' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip().splitlines()[-1] == "False"
