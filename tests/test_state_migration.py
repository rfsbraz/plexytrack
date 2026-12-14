import json
import importlib


def setup_modules(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    state_dir = tmp_path / "state"
    monkeypatch.setenv("PLEXYTRACK_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("PLEXYTRACK_STATE_DIR", str(state_dir))
    plex_utils = importlib.reload(importlib.import_module("plex_utils"))
    app = importlib.reload(importlib.import_module("app"))
    return plex_utils, app, config_dir, state_dir


def test_migrates_v1_state_no_safe_mode(tmp_path, monkeypatch):
    plex_utils, _, config_dir, _ = setup_modules(tmp_path, monkeypatch)
    legacy = {"lastSync": "2024-01-01T00:00:00Z", "guid_cache": {"x": "y"}}
    config_dir.mkdir()
    (config_dir / "state.json").write_text(json.dumps(legacy))

    plex_utils.migrate_legacy_state()
    state = plex_utils.load_state()

    assert state["schema"] == 2
    assert state["lastSync"] == legacy["lastSync"]
    assert state["guid_cache"] == legacy["guid_cache"]
    assert not (config_dir / "state.json").exists()

    sync_watched = False
    safe_mode = state.get("lastSync") is None and not sync_watched
    assert not safe_mode


