"""Project metadata stays consistent: pyproject, uv.lock, requirements.txt, APP_VERSION."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    with open(ROOT / name, "rb") as fh:
        return tomllib.load(fh)


def _normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def test_requires_python_is_312_or_newer():
    assert _load("pyproject.toml")["project"]["requires-python"] == ">=3.12"


def test_direct_dependencies_are_pinned_exactly():
    deps = _load("pyproject.toml")["project"]["dependencies"]
    assert deps, "no runtime dependencies declared"
    for dep in deps:
        assert re.fullmatch(r"[A-Za-z0-9_.-]+==\d[\w.]*", dep), dep


def test_lock_matches_pyproject_pins():
    pins = {
        _normalize(d.split("==")[0]): d.split("==")[1]
        for d in _load("pyproject.toml")["project"]["dependencies"]
    }
    locked = {_normalize(p["name"]): p["version"] for p in _load("uv.lock")["package"]}
    for name, version in pins.items():
        assert locked.get(name) == version, name


def test_requirements_txt_is_exported_from_the_lock():
    locked = {_normalize(p["name"]): p["version"] for p in _load("uv.lock")["package"]}
    lines = [
        line.strip()
        for line in (ROOT / "requirements.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert lines
    for line in lines:
        name, version = line.split(";")[0].strip().split("==")
        assert locked[_normalize(name)] == version, line


def test_project_is_named_simklarr_in_pyproject_and_lock():
    project = _load("pyproject.toml")["project"]
    assert project["name"] == "simklarr"
    assert "Trakt" not in project["description"]
    for url in _load("pyproject.toml")["project"]["urls"].values():
        assert url.startswith("https://github.com/rfsbraz/simklarr")
    assert "simklarr" in {p["name"] for p in _load("uv.lock")["package"]}


def test_project_version_matches_app_version_markers():
    version = _load("pyproject.toml")["project"]["version"]
    lock_version = next(
        p["version"] for p in _load("uv.lock")["package"] if p["name"] == "simklarr"
    )
    assert lock_version == version
    for module in ("app.py", "simkl_utils.py"):
        text = (ROOT / module).read_text()
        match = re.search(r'APP_VERSION = "v([^"]+)"\s+# x-release-please-version', text)
        assert match and match.group(1) == version, module
