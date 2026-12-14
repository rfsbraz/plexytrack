"""Regression tests for issue #5.

A title Simkl already tracks (watching, completed, hold, dropped) must not be
sent back to plan-to-watch just because it is still on the Plex watchlist.
"""

import os
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock

_TMP = tempfile.mkdtemp(prefix="plexytrack_wl_tracked_")
os.environ.setdefault("PLEXYTRACK_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("PLEXYTRACK_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["PLEXYTRACK_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["PLEXYTRACK_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

import simkl_utils as su  # noqa: E402

FH = {"simkl-api-key": "k"}
OTHER_STATUSES = ["watching", "completed", "hold", "dropped"]


def _plex_item(title, item_type, guid_id):
    it = MagicMock()
    it.title = title
    it.type = item_type
    it.year = 2019
    it.guids = [SimpleNamespace(id=guid_id)]
    return it


def _plex(watchlist):
    plex = MagicMock()
    plex.watchlist.return_value = watchlist
    account = MagicMock()
    plex.myPlexAccount.return_value = account
    return plex, account


def _spy(monkeypatch, simkl_data):
    monkeypatch.setattr(su, "get_simkl_watchlist", lambda h: simkl_data)
    sent = []
    monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: sent.append(k))
    monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: MagicMock())
    return sent


@pytest.mark.parametrize("status", OTHER_STATUSES)
class TestTrackedTitlesAreNotReAdded:
    def test_show(self, monkeypatch, status):
        plex, account = _plex([_plex_item("Pennyworth", "show", "tmdb://79588")])
        sent = _spy(monkeypatch, {
            "movies": [],
            "shows": [{"status": status, "show": {"title": "Pennyworth", "ids": {"tmdb": 79588, "imdb": "tt7"}}}],
        })

        assert su.sync_watchlist_plex_simkl(plex, FH) == (0, 0)
        assert sent == []
        account.addToWatchlist.assert_not_called()

    def test_movie(self, monkeypatch, status):
        plex, account = _plex([_plex_item("M", "movie", "imdb://tt1")])
        sent = _spy(monkeypatch, {
            "movies": [{"status": status, "movie": {"title": "M", "ids": {"imdb": "tt1"}}}],
            "shows": [],
        })

        assert su.sync_watchlist_plex_simkl(plex, FH) == (0, 0)
        assert sent == []
        account.addToWatchlist.assert_not_called()


@pytest.mark.parametrize("status", ["plantowatch"] + OTHER_STATUSES)
def test_anime_bucket_titles_are_not_re_added(monkeypatch, status):
    plex, _ = _plex([_plex_item("Frieren", "show", "tvdb://424536")])
    sent = _spy(monkeypatch, {
        "movies": [],
        "shows": [],
        "anime": [{"status": status, "show": {"title": "Frieren", "ids": {"tvdb": 424536, "anidb": 17617}}}],
    })

    assert su.sync_watchlist_plex_simkl(plex, FH) == (0, 0)
    assert sent == []


def test_title_absent_from_simkl_is_still_added(monkeypatch):
    plex, _ = _plex([_plex_item("New", "show", "tmdb://1")])
    sent = _spy(monkeypatch, {
        "movies": [],
        "shows": [{"status": "watching", "show": {"title": "Other", "ids": {"tmdb": 2}}}],
    })

    assert su.sync_watchlist_plex_simkl(plex, FH) == (1, 0)
    assert sent[0]["shows"][0]["ids"] == {"tmdb": 1}
    assert sent[0]["target_list"] == "plantowatch"


@pytest.mark.parametrize("status", OTHER_STATUSES)
def test_simkl_to_plex_only_copies_plan_to_watch(monkeypatch, status):
    plex, account = _plex([])
    _spy(monkeypatch, {
        "movies": [],
        "shows": [{"status": status, "show": {"title": "S", "ids": {"tmdb": 9}}}],
    })

    assert su.sync_watchlist_plex_simkl(plex, FH) == (0, 0)
    account.addToWatchlist.assert_not_called()


def test_tracked_movie_does_not_hide_show_with_same_tmdb(monkeypatch):
    plex, _ = _plex([_plex_item("Show", "show", "tmdb://1399")])
    sent = _spy(monkeypatch, {
        "movies": [{"status": "completed", "movie": {"title": "Movie", "ids": {"tmdb": 1399}}}],
        "shows": [],
    })

    assert su.sync_watchlist_plex_simkl(plex, FH) == (1, 0)
    assert sent[0]["shows"][0]["ids"] == {"tmdb": 1399}


def test_anime_movie_in_anime_bucket_matches_plex_movie(monkeypatch):
    plex, _ = _plex([_plex_item("Your Name", "movie", "tmdb://372058")])
    sent = _spy(monkeypatch, {
        "movies": [],
        "shows": [],
        "anime": [{
            "status": "completed",
            "anime_type": "movie",
            "show": {"title": "Your Name", "ids": {"tmdb": 372058, "anidb": 10229}},
        }],
    })

    assert su.sync_watchlist_plex_simkl(plex, FH) == (0, 0)
    assert sent == []
