"""Run the real simklarr CLI in a fake world where nothing may be written.

Used by test_no_write_guard.py in a subprocess, so the app's module constants (AUTH_FILE,
STATE_FILE, ...) point into the temp dirs the test made. Two guards sit under the code, not
at each call site:

* HTTP: requests' HTTPAdapter.send answers GET and HEAD from a fake Plex, plex.tv, Plex
  Discover and Simkl. Anything else is recorded as a violation and refused. Raw sockets are
  refused too. This covers requests, plexapi and any write helper added later.
* Files: open() in a write mode, os.open with write flags, rename, replace, remove, mkdir
  and friends are recorded as violations and refused, except for the one path the test allows.

Usage: nowrite_harness.py ROOT MODE ALLOWED_PATH|- [--selftest | CLI ARGS...]
MODE is ok, plextv500 or simkl500mid. Prints one JSON line.
"""

import contextlib
import hashlib
import io
import json
import os
import re
import socket
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter

ROOT, MODE, ALLOWED = sys.argv[1], sys.argv[2], sys.argv[3]
ARGV = sys.argv[4:]
REPO = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, REPO)
os.chdir(REPO)

VIOLATIONS = []
REQUESTS = []


def mk(status, body, ctype="text/xml"):
    r = requests.Response()
    r.status_code = status
    r._content = body if isinstance(body, bytes) else body.encode()
    r.headers["Content-Type"] = ctype
    return r


def guids(*g):
    return "".join('<Guid id="%s"/>' % x for x in g)


def movie(key, title, guid, extra=""):
    return ('<Video ratingKey="%d" key="/library/metadata/%d" guid="plex://movie/%d" type="movie" '
            'title="%s" year="2020" %s>%s</Video>' % (key, key, key, title, extra, guids(guid)))


def container(inner):
    return '<MediaContainer size="1" machineIdentifier="abc" friendlyName="fake" version="1.40">%s</MediaContainer>' % inner


def plex_local(p):
    if p == "/library/sections":
        return mk(200, container('<Directory key="1" type="movie" title="Movies" agent="x" uuid="u1"/>'))
    if re.match(r"/library/sections/1/(all|search)", p):
        return mk(200, container(movie(11, "Fictional Plex Film", "imdb://tt1111111", 'userRating="9.0" viewCount="1"')
                                 + movie(12, "Fictional Library Film", "imdb://tt2222222")
                                 + movie(13, "Fictional Wanted Film", "imdb://tt5555555")))
    if p.startswith("/status/sessions/history"):
        return mk(200, container('<Video historyKey="/status/sessions/history/1" key="/library/metadata/11" '
                                 'ratingKey="11" title="Fictional Plex Film" type="movie" viewedAt="1760000000" '
                                 'accountID="1" librarySectionID="1"/>'))
    m = re.match(r"/library/metadata/(\d+)", p)
    if m and int(m.group(1)) == 11:
        return mk(200, container(movie(11, "Fictional Plex Film", "imdb://tt1111111", 'userRating="9.0" viewCount="1"')))
    if m and int(m.group(1)) == 12:
        return mk(200, container(movie(12, "Fictional Library Film", "imdb://tt2222222")))
    if m and int(m.group(1)) == 13:
        return mk(200, container(movie(13, "Fictional Wanted Film", "imdb://tt5555555")))
    if p.startswith("/library/all") or "hubs/search" in p:
        return mk(200, container(movie(12, "Fictional Library Film", "imdb://tt2222222")))
    return mk(200, container(""))


def plex_tv(url, p):
    if "provider.plex.tv" in url and p.endswith("/userState"):
        return mk(200, '<MediaContainer size="1"><UserState ratingKey="x" viewCount="0"/></MediaContainer>')
    if "discover.provider.plex.tv" in url:
        return mk(200, '<MediaContainer size="1"><Video ratingKey="aa" key="/library/metadata/aa" type="movie" '
                       'title="Fictional Watchlist Film" year="2021" guid="plex://movie/aa">%s</Video></MediaContainer>'
                  % guids("imdb://tt4444444"))
    if MODE == "plextv500":
        return mk(500, "boom", "text/plain")
    if p.endswith("/user") or p.endswith("/account"):
        return mk(200, '<user id="1" uuid="u" username="me" title="me" email="x@x" authToken="t" friendlyName="me" '
                       'thumb="" hasPassword="1" restricted="0" scrobbleTypes="" protected="0" home="1" homeSize="1" '
                       'maxHomeSize="15" certificateVersion="2" rememberExpiresAt="0" anonymous="0" joined_at="1" '
                       'mailing_list_status="x" mailing_list_active="0" country="PT"><subscription active="1" '
                       'status="Active" plan="lifetime"/><profile autoSelectAudio="1" defaultAudioLanguage="en" '
                       'defaultSubtitleLanguage="en" autoSelectSubtitle="0" defaultSubtitleAccessibility="0" '
                       'defaultSubtitleForced="0"/><entitlements/><roles/></user>')
    return mk(200, '<MediaContainer size="0"/>')


def simkl(p):
    def j(d):
        return mk(200, json.dumps(d), "application/json")

    if MODE == "simkl500mid" and p == "/sync/ratings":
        return mk(500, "boom", "text/plain")
    if p == "/sync/all-items":
        return j({"movies": [
            {"status": "completed", "last_watched_at": "2026-01-02T00:00:00Z",
             "movie": {"title": "Fictional Simkl Film", "year": 2021, "ids": {"imdb": "tt2222222"}}},
            {"status": "plantowatch", "movie": {"title": "Fictional Wanted Film", "year": 2022, "ids": {"imdb": "tt5555555"}}}],
            "shows": [], "anime": []})
    if p == "/sync/ratings":
        return j({"movies": [{"rating": 4, "movie": {"ids": {"imdb": "tt1111111"}}, "ids": {"imdb": "tt1111111"}}], "shows": []})
    if p == "/sync/activities":
        return j({"all": "2026-01-01T00:00:00Z", "movies": {"rated_at": "2026-01-01T00:00:00Z"}})
    return j({})


def guarded_send(self, request, **kwargs):
    method = request.method.upper()
    REQUESTS.append([method, request.url.split("?")[0]])
    if method not in ("GET", "HEAD"):
        VIOLATIONS.append(f"http {method} {request.url.split('?')[0]}")
        raise requests.ConnectionError(f"{method} blocked by the no-write guard")
    u = urlparse(request.url)
    if "api.simkl.com" in u.netloc:
        r = simkl(u.path)
    elif "plex.local" in u.netloc:
        r = plex_local(u.path)
    elif "plex.tv" in u.netloc:
        r = plex_tv(request.url, u.path)
    else:
        r = mk(404, "unexpected host")
    r.url, r.request, r.connection = request.url, request, self
    return r


def refuse_socket(self, *args, **kwargs):
    VIOLATIONS.append(f"socket {args}")
    raise OSError("socket blocked by the no-write guard")


WRITE_MODE = re.compile(r"[wax+]")
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


TEMP_FILES = set()


def allowed(path):
    """The report path, or the temp file the report is written to before it is moved into place."""
    if ALLOWED == "-":
        return False
    full = os.path.abspath(os.fspath(path))
    if full == os.path.abspath(ALLOWED):
        return True
    name = os.path.basename(full)
    if os.path.dirname(full) == os.path.dirname(os.path.abspath(ALLOWED)) and name.startswith(".") and name.endswith(".tmp"):
        TEMP_FILES.add(full)
        return True
    return False


def allowed_replace(src, dst):
    return (ALLOWED != "-" and os.path.abspath(os.fspath(dst)) == os.path.abspath(ALLOWED)
            and os.path.abspath(os.fspath(src)) in TEMP_FILES)


def install_file_guard():
    real_open = io.open

    def guarded_open(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)) and WRITE_MODE.search(mode) and not allowed(file):
            VIOLATIONS.append(f"open {os.fspath(file)!r} mode {mode}")
            raise PermissionError(f"write to {file!r} blocked by the no-write guard")
        return real_open(file, mode, *args, **kwargs)

    def guarded_os_open(path, flags, *args, **kwargs):
        if flags & WRITE_FLAGS and not allowed(path):
            VIOLATIONS.append(f"os.open {os.fspath(path)!r}")
            raise PermissionError(f"write to {path!r} blocked by the no-write guard")
        return real_os_open(path, flags, *args, **kwargs)

    real_os_open = os.open
    io.open = guarded_open
    import builtins
    builtins.open = guarded_open
    os.open = guarded_os_open
    for name in ("rename", "replace", "remove", "unlink", "rmdir", "mkdir", "makedirs", "chmod", "utime", "symlink", "link", "truncate"):
        real = getattr(os, name)

        def make(name, real):
            def refuse(*args, **kwargs):
                if name == "replace" and len(args) >= 2 and allowed_replace(args[0], args[1]):
                    return real(*args, **kwargs)
                VIOLATIONS.append(f"os.{name} {[str(a) for a in args][:2]}")
                raise PermissionError(f"os.{name} blocked by the no-write guard")
            return refuse
        setattr(os, name, make(name, real))


def tree(root, skip):
    seen = {}
    for p in sorted(Path(root).rglob("*")):
        if os.path.abspath(p) == os.path.abspath(skip):
            continue
        seen[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
    return seen


def selftest():
    """Prove the guards work: each of these must be recorded and refused."""
    attempts = (
        lambda: requests.post("https://api.simkl.com/sync/ratings", json={}),
        lambda: requests.delete("https://plex.local:32400/library/metadata/1"),
        lambda: open(os.path.join(ROOT, "config", "auth.json"), "w"),
        lambda: os.replace(os.path.join(ROOT, "config", "a"), os.path.join(ROOT, "config", "b")),
        lambda: Path(ROOT, "state", "state.json").write_text("{}"),
        lambda: socket.create_connection(("127.0.0.1", 9)),
    )
    for attempt in attempts:
        with contextlib.suppress(Exception):
            attempt()


import simkl_utils  # noqa: E402,F401  (import everything before the guards so import-time work is not counted)
import app  # noqa: E402,F401
import simklarr.cli as cli  # noqa: E402
import simklarr.preview  # noqa: E402,F401

os.path.ismount = lambda p: True  # temp dirs are not mount points
before = tree(ROOT, ALLOWED)
HTTPAdapter.send = guarded_send
socket.socket.connect = refuse_socket
install_file_guard()

rc, out = None, io.StringIO()
try:
    with contextlib.redirect_stdout(out):
        if ARGV == ["--selftest"]:
            selftest()
            rc = 0
        else:
            rc = cli.main(ARGV)
except SystemExit as exc:
    rc = ["exit", exc.code]
except Exception as exc:  # a refused write surfaces here
    rc = ["exception", repr(exc)]
after = tree(ROOT, ALLOWED)
changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
print(json.dumps({"rc": rc, "violations": VIOLATIONS, "changed": changed, "requests": REQUESTS, "stdout": out.getvalue()}))
