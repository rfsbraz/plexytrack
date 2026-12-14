"""Regression tests for the Plex <-> Simkl watchlist sync (issue #2).

A run used to end in ``result=error`` because titles were matched on a single
preferred id and the Plex watchlist add was one batch call that aborted on the
first title already on the watchlist.
"""

import os
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock

_TMP = tempfile.mkdtemp(prefix="plexytrack_wl_err_")
os.environ.setdefault("PLEXYTRACK_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("PLEXYTRACK_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["PLEXYTRACK_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["PLEXYTRACK_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from plexapi.exceptions import BadRequest  # noqa: E402

import simkl_utils as su  # noqa: E402

FH = {"simkl-api-key": "k"}


def _plex_item(title, item_type, *guid_ids):
    it = MagicMock()
    it.title = title
    it.type = item_type
    it.year = 2019
    it.guids = [SimpleNamespace(id=g) for g in guid_ids]
    return it


def _plex(watchlist):
    plex = MagicMock()
    plex.watchlist.return_value = watchlist
    account = MagicMock()
    plex.myPlexAccount.return_value = account
    return plex, account


def _simkl(monkeypatch, shows=(), movies=()):
    monkeypatch.setattr(su, "get_simkl_watchlist", lambda h: {
        "movies": [{"status": "plantowatch", "movie": m} for m in movies],
        "shows": [{"status": "plantowatch", "show": s} for s in shows],
    })


class TestAnyIdMatching:
    def test_plex_tmdb_only_matches_simkl_with_imdb_tmdb_tvdb(self, monkeypatch):
        # Top Boy: Plex only has tmdb, Simkl has imdb + tmdb + tvdb.
        plex, account = _plex([_plex_item("Top Boy", "show", "tmdb://93544")])
        _simkl(monkeypatch, shows=[
            {"title": "Top Boy", "ids": {"imdb": "tt11537198", "tmdb": 93544, "tvdb": 439718}},
        ])
        sent = []
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: sent.append(k))
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: MagicMock())

        assert su.sync_watchlist_plex_simkl(plex, FH) == (0, 0)
        assert sent == []
        account.addToWatchlist.assert_not_called()

    def test_plex_imdb_matches_simkl_without_imdb(self, monkeypatch):
        plex, account = _plex([_plex_item("X", "movie", "imdb://tt1", "tmdb://5")])
        _simkl(monkeypatch, movies=[{"title": "X", "ids": {"tmdb": 5}}])
        sent = []
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: sent.append(k))
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: MagicMock())

        assert su.sync_watchlist_plex_simkl(plex, FH) == (0, 0)
        assert sent == []
        account.addToWatchlist.assert_not_called()

    def test_different_titles_still_sync(self, monkeypatch):
        plex, account = _plex([_plex_item("A", "movie", "tmdb://1")])
        _simkl(monkeypatch, movies=[{"title": "B", "ids": {"imdb": "ttB", "tmdb": 2}}])
        sent = []
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: sent.append(k))
        lib_item = MagicMock()
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: lib_item)

        assert su.sync_watchlist_plex_simkl(plex, FH) == (1, 1)
        assert sent[0]["movies"][0]["ids"] == {"tmdb": 1}
        account.addToWatchlist.assert_called_once_with([lib_item])


class TestPerItemPlexAdd:
    def _setup(self, monkeypatch, plex_account_add):
        plex, account = _plex([])
        account.addToWatchlist.side_effect = plex_account_add
        _simkl(monkeypatch, movies=[
            {"title": "One", "ids": {"imdb": "tt1"}},
            {"title": "Two", "ids": {"imdb": "tt2"}},
            {"title": "Three", "ids": {"imdb": "tt3"}},
        ])
        items = {f"imdb://tt{i}": MagicMock(title=n) for i, n in ((1, "One"), (2, "Two"), (3, "Three"))}
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: items[g])
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: None)
        return plex, account, items

    def test_already_on_watchlist_is_skipped_and_rest_are_added(self, monkeypatch, caplog):
        added = []

        def add(batch):
            for it in batch:
                if it.title == "One":
                    raise BadRequest('"One" is already on the watchlist')
                added.append(it.title)

        plex, account, _ = self._setup(monkeypatch, add)
        with caplog.at_level("DEBUG"):
            a_to_simkl, a_to_plex = su.sync_watchlist_plex_simkl(plex, FH)

        assert added == ["Two", "Three"]
        assert a_to_plex == 2
        assert not [r for r in caplog.records if r.levelname == "ERROR"], "run would end as result=error"

    def test_other_failure_is_logged_but_does_not_stop_the_batch(self, monkeypatch, caplog):
        added = []

        def add(batch):
            for it in batch:
                if it.title == "One":
                    raise BadRequest("500 server error")
                added.append(it.title)

        plex, account, _ = self._setup(monkeypatch, add)
        with caplog.at_level("DEBUG"):
            _, a_to_plex = su.sync_watchlist_plex_simkl(plex, FH)

        assert added == ["Two", "Three"]
        assert a_to_plex == 2
        assert [r for r in caplog.records if r.levelname == "ERROR"], "real failures stay visible"


class TestMediaTypeScope:
    def test_plex_show_and_simkl_movie_with_same_tmdb_do_not_match(self, monkeypatch):
        # TMDB numbers movies and shows separately, so 1399 can be both.
        plex, account = _plex([_plex_item("Show", "show", "imdb://ttSHOW", "tmdb://1399")])
        _simkl(monkeypatch, movies=[{"title": "Movie", "ids": {"imdb": "ttMOVIE", "tmdb": 1399}}])
        sent = []
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: sent.append(k))
        lib_item = MagicMock()
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: lib_item)

        assert su.sync_watchlist_plex_simkl(plex, FH) == (1, 1)
        assert sent[0]["shows"][0]["ids"] == {"imdb": "ttSHOW"}
        account.addToWatchlist.assert_called_once_with([lib_item])

    def test_plex_movie_and_simkl_show_with_same_tvdb_do_not_match(self, monkeypatch):
        plex, account = _plex([_plex_item("Movie", "movie", "tvdb://77")])
        _simkl(monkeypatch, shows=[{"title": "Show", "ids": {"tvdb": 77}}])
        sent = []
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: sent.append(k))
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: MagicMock())

        assert su.sync_watchlist_plex_simkl(plex, FH) == (1, 1)

    def test_empty_id_guids_never_match(self, monkeypatch):
        plex, _ = _plex([_plex_item("A", "movie", "tmdb://")])
        _simkl(monkeypatch, movies=[{"title": "B", "ids": {"tmdb": ""}}])
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: None)
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: pytest.fail("empty ids must not be looked up"))

        assert su.sync_watchlist_plex_simkl(plex, FH)[1] == 0


class TestRateLimit:
    def test_429_stops_the_batch_after_one_error(self, monkeypatch, caplog):
        plex, account = _plex([])
        account.addToWatchlist.side_effect = BadRequest(
            "(429) too_many_requests https://discover.provider.plex.tv/actions/addToWatchlist; slow down"
        )
        _simkl(monkeypatch, movies=[{"title": str(i), "ids": {"imdb": f"tt{i}"}} for i in range(5)])
        monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: MagicMock())
        monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: None)

        with caplog.at_level("DEBUG"):
            _, a_to_plex = su.sync_watchlist_plex_simkl(plex, FH)

        assert account.addToWatchlist.call_count == 1
        assert a_to_plex == 0
        assert len([r for r in caplog.records if r.levelname == "ERROR"]) == 1
