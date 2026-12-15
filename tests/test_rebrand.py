"""The project is named Simklarr. Pages, headers and metadata say so."""

import subprocess
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="simklarr_brand_")
os.environ.setdefault("SIMKLARR_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("SIMKLARR_STATE_DIR", os.path.join(_TMP, "state"))

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import simkl_utils  # noqa: E402

CREDIT = "forked from jorgepb96/plexytrack by Drakonis96"
NOTICE = (
    "Trakt support has been removed. I don't agree with the direction Trakt has taken, "
    "so this project only syncs Plex with Simkl. If you need Trakt, the last upstream "
    "release (v0.5.7) still has it."
)


def test_app_name_and_user_agent():
    assert app.APP_NAME == "Simklarr"
    assert simkl_utils.APP_NAME == "Simklarr"
    assert app.USER_AGENT.startswith("Simklarr / ")
    assert simkl_utils.USER_AGENT.startswith("Simklarr / ")


def test_server_header_and_page_titles():
    client = app.app.test_client()
    resp = client.get("/login")
    assert resp.headers["Server"] == "Simklarr"
    assert "<title>Simklarr - Login</title>" in resp.get_data(as_text=True)

    with client.session_transaction() as session:
        session["authenticated"] = True
    for path, title in (("/", "Sync"), ("/config", "Tracker Login"), ("/settings", "Settings")):
        html = client.get(path).get_data(as_text=True)
        assert "plexytrack" not in html.lower().replace("drakonis96/plexytrack", ""), path
        assert f"<title>Simklarr - {title}" in html, path


def test_readme_notice_then_name_and_credit():
    text = (ROOT / "README.md").read_text()
    assert text.startswith(NOTICE)
    assert "# Simklarr" in text
    assert CREDIT in text
    assert "ghcr.io/rfsbraz/simklarr" in text


def test_compose_uses_simklarr_image():
    text = (ROOT / "docker-compose.yml").read_text()
    assert "image: ghcr.io/rfsbraz/simklarr" in text
    assert "drakonis96/plexytrack" not in text


def test_unraid_template_renamed():
    assert not (ROOT / "unraid-template" / "plexytrack.xml").exists()
    tree = ET.parse(ROOT / "unraid-template" / "simklarr.xml").getroot()
    text = lambda tag: tree.find(tag).text  # noqa: E731
    assert text("Name") == "Simklarr"
    assert text("Repository") == "ghcr.io/rfsbraz/simklarr"
    assert text("Registry") == "https://github.com/rfsbraz/simklarr/pkgs/container/simklarr"
    assert text("Support") == "https://github.com/rfsbraz/simklarr/issues"
    assert text("Project") == "https://github.com/rfsbraz/simklarr"
    assert text("ReadMe") == "https://github.com/rfsbraz/simklarr/blob/main/README.md"
    assert text("TemplateURL") == (
        "https://raw.githubusercontent.com/rfsbraz/simklarr/main/unraid-template/simklarr.xml"
    )
    assert text("Icon") == "https://raw.githubusercontent.com/rfsbraz/simklarr/main/static/logo2.png"
    assert CREDIT in text("Overview")
    # Existing installs keep their appdata folders.
    paths = [c.get("Default") for c in tree.findall("Config") if c.get("Type") == "Path"]
    assert all("appdata/plexytrack/" in p for p in paths)


def test_no_url_points_at_the_old_repo():
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    skip = {"CHANGELOG.md", "tests/test_rebrand.py"}
    hits = []
    for name in tracked:
        if name in skip:
            continue
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        if "rfsbraz/plexytrack" in text:
            hits.append(name)
    assert hits == []


def test_csrf_cookie_is_named_for_simklarr():
    assert app.CSRF_COOKIE_NAME == "simklarr_csrf"
    assert "simklarr_csrf" in (ROOT / "static" / "app.js").read_text(encoding="utf-8")


def test_theme_key_is_renamed_and_the_old_key_is_still_read():
    for name in ("static/app.js", "templates/login.html", "templates/account_password.html"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "'simklarr-theme'" in text, name
        # A saved theme under the old key keeps applying.
        assert "getItem('plexytrack-theme')" in text, name
        assert "setItem('plexytrack-theme'" not in text, name


def test_users_page_state_key_is_renamed():
    text = (ROOT / "templates" / "users.html").read_text(encoding="utf-8")
    assert "simklarrUsersState" in text
    assert "plexytrackUsersState" not in text


def test_docker_scripts_use_the_simklarr_name():
    for name in (".github/workflows/docker-image.yml", ".github/scripts/smoke-test.sh"):
        assert "plexytrack" not in (ROOT / name).read_text(encoding="utf-8").lower(), name
