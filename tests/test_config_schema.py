"""The committed JSON Schemas describe the real settings and env vars."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import config_schema as cs

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = cs.load_schema("settings")
ENV = cs.load_schema("env")

# Set by the app at runtime, so they are not configuration.
INTERNAL_ENV = {"SIMKL_ACCESS_TOKEN", "SIMKL_EXPIRES_AT", "PLEX_BASE_URL"}


def _paths(violations):
    return {v.path: v.kind for v in violations}


# --- the validator ---------------------------------------------------------


def test_valid_settings_pass():
    assert cs.validate({"minutes": 30, "watched": False, "history_direction": "both"}, SETTINGS) == []


def test_empty_settings_pass():
    assert cs.validate({}, SETTINGS) == []


@pytest.mark.parametrize(
    "data, path, kind",
    [
        ({"minutes": "60"}, "minutes", "type"),
        ({"minutes": 0}, "minutes", "range"),
        ({"minutes": True}, "minutes", "type"),
        ({"watched": "yes"}, "watched", "type"),
        ({"history_direction": "sideways"}, "history_direction", "enum"),
        ({"watchlist_conflict_resolution": "newest"}, "watchlist_conflict_resolution", "enum"),
        ({"watchlist": True}, "watchlist", "unknown_key"),
        ({"redirect_uris": {"simkl": {"active": 5}}}, "redirect_uris.simkl.active", "type"),
        ({"redirect_uris": {"simkl": {"saved": ["a", 1]}}}, "redirect_uris.simkl.saved[1]", "type"),
    ],
)
def test_settings_errors_are_reported_by_field_path(data, path, kind):
    assert _paths(cs.validate(data, SETTINGS)) == {path: kind}


def test_whole_number_floats_count_as_integers_but_booleans_do_not():
    assert cs.validate({"minutes": 60.0}, SETTINGS) == []
    assert _paths(cs.validate({"minutes": 60.5}, SETTINGS)) == {"minutes": "type"}
    assert _paths(cs.validate({"minutes": True}, SETTINGS)) == {"minutes": "type"}


def test_settings_must_be_an_object():
    assert _paths(cs.validate([], SETTINGS)) == {"": "type"}


def test_env_values_are_coerced_and_checked():
    values, problems = cs.coerce_env(
        {
            "SIMKLARR_HSTS": "On",
            "SIMKLARR_HSTS_MAX_AGE": "60",
            "SIMKLARR_LOG_LEVEL": "debug",
            "PLEX_BASEURL": "http://plex:32400",
        },
        ENV,
    )
    assert problems == []
    assert values["SIMKLARR_HSTS"] is True
    assert values["SIMKLARR_HSTS_MAX_AGE"] == 60
    assert values["SIMKLARR_LOG_LEVEL"] == "DEBUG"
    assert values["PLEX_BASEURL"] == "http://plex:32400"


def test_env_errors_name_the_variable_that_is_set():
    _, problems = cs.coerce_env(
        {
            "SIMKLARR_HSTS": "enabled",
            "PLEXYTRACK_HSTS_MAX_AGE": "a lot",
            "SIMKLARR_LOG_LEVEL": "loud",
            "SIMKLARR_TRUSTED_PROXY_COUNT": "-1",
            "SIMKLARR_HSTSS": "true",
        },
        ENV,
    )
    assert _paths(problems) == {
        "SIMKLARR_HSTS": "type",
        "PLEXYTRACK_HSTS_MAX_AGE": "type",
        "SIMKLARR_LOG_LEVEL": "enum",
        "SIMKLARR_TRUSTED_PROXY_COUNT": "range",
        "SIMKLARR_HSTSS": "unknown_key",
    }


def test_env_legacy_prefix_is_a_fallback_and_new_prefix_wins():
    values, problems = cs.coerce_env(
        {"PLEXYTRACK_MIN_PASSWORD_LENGTH": "10", "PLEXYTRACK_HSTS_MAX_AGE": "5", "SIMKLARR_HSTS_MAX_AGE": "9"},
        ENV,
    )
    assert problems == []
    assert values["SIMKLARR_MIN_PASSWORD_LENGTH"] == 10
    assert values["SIMKLARR_HSTS_MAX_AGE"] == 9


def test_empty_env_values_count_as_unset():
    values, problems = cs.coerce_env({"SIMKLARR_HSTS": "", "PLEXYTRACK_HSTS": "false"}, ENV)
    assert problems == []
    assert values["SIMKLARR_HSTS"] is False


def test_string_values_are_kept_exactly_and_parsed_values_are_trimmed():
    values, problems = cs.coerce_env(
        {"SIMKLARR_CONFIG_DIR": "/config with spaces ", "SIMKLARR_HSTS": " true ", "SIMKLARR_LOG_BUFFER": " 300 "},
        ENV,
    )
    assert problems == []
    assert values == {"SIMKLARR_CONFIG_DIR": "/config with spaces ", "SIMKLARR_HSTS": True, "SIMKLARR_LOG_BUFFER": 300}


def test_a_password_minimum_the_app_cannot_satisfy_is_rejected():
    _, problems = cs.coerce_env({"SIMKLARR_MIN_PASSWORD_LENGTH": "1025"}, ENV)
    assert _paths(problems) == {"SIMKLARR_MIN_PASSWORD_LENGTH": "range"}


def test_unrelated_env_vars_are_ignored():
    assert cs.coerce_env({"PATH": "/bin", "HOME": "/root"}, ENV) == ({}, [])


# --- the schemas match the app ---------------------------------------------

SAVE_PROBE = (
    "import json, app;"
    "app.SETTINGS_FILE = %r;"
    "app.save_settings();"
)


def _saved_settings(tmp_path):
    target = tmp_path / "settings.json"
    env = dict(os.environ, SIMKLARR_CONFIG_DIR=str(tmp_path), SIMKLARR_STATE_DIR=str(tmp_path))
    subprocess.run(
        [sys.executable, "-c", SAVE_PROBE % str(target)],
        cwd=ROOT, env=env, check=True, capture_output=True,
    )
    return json.loads(target.read_text())


def test_settings_schema_lists_exactly_the_keys_the_app_saves(tmp_path):
    saved = _saved_settings(tmp_path)
    assert set(SETTINGS["properties"]) - {"$schema"} == set(saved)


def test_settings_schema_defaults_are_the_app_defaults(tmp_path):
    props = SETTINGS["properties"]
    for key, value in _saved_settings(tmp_path).items():
        if key == "redirect_uris":
            simkl = props[key]["properties"]["simkl"]["properties"]
            assert simkl["saved"]["default"] == value["simkl"]["saved"]
            assert simkl["active"]["default"] == value["simkl"]["active"]
        else:
            assert props[key]["default"] == value, key


def test_a_settings_file_saved_by_the_app_is_valid(tmp_path):
    assert cs.validate(_saved_settings(tmp_path), SETTINGS) == []


def _env_names_in_source():
    pattern = re.compile(
        r"""["'](SIMKLARR_[A-Z0-9_]+|PLEX_[A-Z0-9_]+|SIMKL_[A-Z0-9_]+|FLASK_SECRET_KEY)["']"""
    )
    found = set()
    for path in ROOT.glob("*.py"):
        found |= set(pattern.findall(path.read_text()))
    return found - INTERNAL_ENV


def test_env_schema_has_every_variable_the_source_reads():
    missing = _env_names_in_source() - set(ENV["properties"])
    assert not missing, f"add these to schema/env.schema.json: {sorted(missing)}"


def test_env_schema_has_no_prefixed_variable_the_source_does_not_read():
    prefixed = {n for n in ENV["properties"] if n.startswith("SIMKLARR_")}
    assert prefixed <= _env_names_in_source()


def test_env_defaults_are_the_app_defaults():
    import app

    assert ENV["properties"]["SIMKLARR_TRUSTED_PROXY_COUNT"]["default"] == app.TRUSTED_PROXY_COUNT
    assert ENV["properties"]["SIMKLARR_MIN_PASSWORD_LENGTH"]["default"] == app.MIN_PASSWORD_LENGTH
    assert ENV["properties"]["SIMKLARR_MIN_PASSWORD_LENGTH"]["maximum"] == app.MAX_PASSWORD_LENGTH
    assert ENV["properties"]["SIMKLARR_MAX_UPLOAD_MB"]["default"] == app.MAX_CONTENT_LENGTH_MB
    assert ENV["properties"]["SIMKLARR_HSTS"]["default"] is app.HSTS_ENABLED
    assert ENV["properties"]["SIMKLARR_HSTS_MAX_AGE"]["default"] == app.HSTS_MAX_AGE
    assert ENV["properties"]["SIMKLARR_SECURE_COOKIES"]["default"] is app.SECURE_COOKIES


# --- examples and docs ------------------------------------------------------


def test_sample_settings_file_is_valid():
    sample = json.loads((ROOT / "settings.example.json").read_text())
    assert sample["$schema"].endswith("schema/settings.schema.json")
    assert cs.validate(sample, SETTINGS) == []


def test_env_example_values_are_valid():
    environ = {}
    for line in (ROOT / ".env.example").read_text().splitlines():
        match = re.match(r"^#? ?([A-Z][A-Z0-9_]*)=([^ #]*)", line)
        if match:
            environ[match.group(1)] = match.group(2)
    assert "SIMKLARR_CONFIG_DIR" in environ
    _, problems = cs.coerce_env(environ, ENV)
    assert problems == []


@pytest.mark.parametrize("name", ["README.md", ".env.example"])
def test_docs_point_at_the_schemas(name):
    text = (ROOT / name).read_text()
    assert "schema/settings.schema.json" in text
    assert "schema/env.schema.json" in text


# --- nothing changes for existing setups -----------------------------------

LOAD_PROBE = (
    "import json, app;"
    "app.SETTINGS_FILE = %r;"
    "app.load_settings();"
    "print(json.dumps([app.SYNC_INTERVAL_MINUTES, app.SYNC_WATCHLISTS, app.WATCHLISTS_SYNC_DIRECTION,"
    " app.SYNC_WATCHED]))"
)


def test_schema_key_in_settings_json_changes_nothing(tmp_path):
    body = {"minutes": 15, "watchlists": True, "watchlists_direction": "plex_to_service", "watched": False}
    results = []
    for extra in ({}, {"$schema": "https://example.invalid/settings.schema.json"}):
        target = tmp_path / "settings.json"
        target.write_text(json.dumps({**extra, **body}))
        env = dict(os.environ, SIMKLARR_CONFIG_DIR=str(tmp_path), SIMKLARR_STATE_DIR=str(tmp_path))
        out = subprocess.run(
            [sys.executable, "-c", LOAD_PROBE % str(target)],
            cwd=ROOT, env=env, check=True, capture_output=True, text=True,
        )
        results.append(json.loads(out.stdout.strip().splitlines()[-1]))
    assert results[0] == results[1] == [15, True, "plex_to_service", False]
