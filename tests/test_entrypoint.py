"""docker-entrypoint.sh fixes ownership of the data folders, then drops privileges.

chown, id and setpriv are replaced by stubs that log their arguments, so the
script's logic runs without root.
"""

import os
import shlex
import stat
import subprocess
from pathlib import Path

ENTRYPOINT = Path(__file__).resolve().parent.parent / "docker-entrypoint.sh"


def _stub(bin_dir, name, body):
    path = bin_dir / name
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _run(tmp_path, *, uid="0", env=None, command=("echo", "started"), dirs=True, prefix="SIMKLARR_"):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "calls.log"
    log.touch()
    _stub(bin_dir, "id", f'[ "$1" = "-u" ] && echo {uid}')
    _stub(bin_dir, "chown", f'echo "chown $*" >> {shlex.quote(str(log))}')
    _stub(bin_dir, "setpriv", f'echo "setpriv $*" >> {shlex.quote(str(log))}; shift 3; exec "$@"')
    config, state = tmp_path / "config", tmp_path / "state"
    if dirs:
        config.mkdir(exist_ok=True)
        state.mkdir(exist_ok=True)
    full_env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        f"{prefix}CONFIG_DIR": str(config),
        f"{prefix}STATE_DIR": str(state),
    }
    full_env.update(env or {})
    result = subprocess.run(
        ["sh", str(ENTRYPOINT), *command],
        env=full_env, capture_output=True, text=True,
    )
    return result, log.read_text().splitlines(), config, state


def test_defaults_to_1000(tmp_path):
    result, calls, config, state = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "started" in result.stdout
    # The folders belong to whoever runs the tests, so they only need a chown
    # when that is not already 1000:1000.
    if (os.getuid(), os.getgid()) != (1000, 1000):
        assert f"chown -R 1000:1000 {config}" in calls
        assert f"chown -R 1000:1000 {state}" in calls
    assert "setpriv --reuid=1000 --regid=1000 --clear-groups echo started" in calls


def test_legacy_dir_names_still_get_their_ownership_fixed(tmp_path):
    result, calls, config, state = _run(tmp_path, env={"PUID": "99", "PGID": "100"}, prefix="PLEXYTRACK_")
    assert result.returncode == 0, result.stderr
    assert f"chown -R 99:100 {config}" in calls
    assert f"chown -R 99:100 {state}" in calls


def test_custom_puid_and_pgid(tmp_path):
    result, calls, config, _ = _run(tmp_path, env={"PUID": "99", "PGID": "100"})
    assert result.returncode == 0, result.stderr
    assert f"chown -R 99:100 {config}" in calls
    assert "setpriv --reuid=99 --regid=100 --clear-groups echo started" in calls


def test_no_chown_when_ownership_already_matches(tmp_path):
    uid, gid = os.getuid(), os.getgid()
    result, calls, _, _ = _run(tmp_path, env={"PUID": str(uid), "PGID": str(gid)})
    assert result.returncode == 0, result.stderr
    assert not [c for c in calls if c.startswith("chown")]
    assert any(c.startswith(f"setpriv --reuid={uid} --regid={gid}") for c in calls)


def test_chown_when_only_the_group_differs(tmp_path):
    uid, gid = os.getuid(), os.getgid()
    result, calls, config, _ = _run(tmp_path, env={"PUID": str(uid), "PGID": str(gid + 1)})
    assert f"chown -R {uid}:{gid + 1} {config}" in calls


def test_missing_data_folders_are_skipped(tmp_path):
    result, calls, _, _ = _run(tmp_path, dirs=False)
    assert result.returncode == 0, result.stderr
    assert not [c for c in calls if c.startswith("chown")]
    assert any(c.startswith("setpriv") for c in calls)


def test_non_root_start_runs_the_command_as_is(tmp_path):
    result, calls, _, _ = _run(tmp_path, uid="1234")
    assert result.returncode == 0, result.stderr
    assert "started" in result.stdout
    assert calls == []


def test_rejects_non_numeric_ids(tmp_path):
    result, calls, _, _ = _run(tmp_path, env={"PUID": "abc"})
    assert result.returncode != 0
    assert "PUID" in result.stderr
    assert calls == []
