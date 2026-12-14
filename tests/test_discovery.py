"""Tests for connections #6 & #7: recommendations + trending -> Plex collections.

Covers the shared utils helpers (ids_to_guid, match_guids_to_plex,
sync_items_to_collection incl. reconciliation) and the Simkl trending CDN
fetch. All network / Plex access is mocked.
"""

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import utils
import simkl_utils as su


# ---------------------------------------------------------------------------
# utils helpers
# ---------------------------------------------------------------------------

class TestIdsToGuid:
    def test_prefers_imdb(self):
        assert utils.ids_to_guid({"imdb": "tt1", "tmdb": 5}) == "imdb://tt1"

    def test_falls_back_to_anidb(self):
        assert utils.ids_to_guid({"anidb": 42}) == "anidb://42"

    def test_none(self):
        assert utils.ids_to_guid({}) is None
        assert utils.ids_to_guid(None) is None


class TestSyncItemsToCollection:
    def _item(self, guid_id, sid=1):
        it = MagicMock()
        it.librarySectionID = sid
        it.guids = [SimpleNamespace(id=guid_id)]
        return it

    def test_adds_new_items(self, monkeypatch):
        a = self._item("imdb://A")
        b = self._item("imdb://B")
        coll = MagicMock()
        coll.items.return_value = [a]  # A already in collection
        section = MagicMock()
        plex = MagicMock()
        plex.library.sectionByID.return_value = section
        monkeypatch.setattr(utils, "ensure_collection", lambda p, s, n, first_item=None: coll)

        total = utils.sync_items_to_collection(plex, [a, b], "Recommended")
        assert total == 2
        coll.addItems.assert_called_once_with([b])
        coll.removeItems.assert_not_called()  # no reconcile

    def test_reconcile_removes_stale(self, monkeypatch):
        a = self._item("imdb://A")
        stale = self._item("imdb://OLD")
        coll = MagicMock()
        coll.items.return_value = [a, stale]  # OLD no longer targeted
        section = MagicMock()
        plex = MagicMock()
        plex.library.sectionByID.return_value = section
        monkeypatch.setattr(utils, "ensure_collection", lambda p, s, n, first_item=None: coll)

        total = utils.sync_items_to_collection(plex, [a], "Trending", reconcile=True)
        assert total == 1
        coll.removeItems.assert_called_once()
        removed = coll.removeItems.call_args[0][0]
        assert removed == [stale]

    def test_empty_target_never_wipes(self, monkeypatch):
        called = []
        monkeypatch.setattr(utils, "ensure_collection", lambda *a, **k: called.append(1))
        assert utils.sync_items_to_collection(MagicMock(), [], "X", reconcile=True) == 0
        assert called == []


# ---------------------------------------------------------------------------
# Simkl trending (CDN)
# ---------------------------------------------------------------------------

class TestSimklTrending:
    SAMPLE = {
        "tv": [{"title": "HotD", "ids": {"imdb": "tt11198330", "tvdb": "371572"}}],
        "anime": [{"title": "AoT", "ids": {"mal": "16498", "anidb": "9541"}}],
    }

    @patch("simkl_utils.requests.get")
    def test_get_trending_fetches_cdn(self, mock_get):
        resp = MagicMock()
        resp.json.return_value = self.SAMPLE
        resp.raise_for_status.return_value = None
        mock_get.return_value = resp
        data = su.get_simkl_trending(period="week")
        assert "tv" in data
        url = mock_get.call_args[0][0]
        assert url.endswith("/trending/week_100.json")

    @patch("simkl_utils.requests.get", side_effect=Exception("net"))
    def test_get_trending_error(self, mock_get):
        assert su.get_simkl_trending() == {}

    def test_extract_guids(self):
        guids = su._simkl_trending_guids(self.SAMPLE)
        assert "imdb://tt11198330" in guids
        assert "anidb://9541" in guids

    def test_sync_trending_materializes(self, monkeypatch):
        monkeypatch.setattr(su, "get_simkl_trending", lambda **k: self.SAMPLE)
        monkeypatch.setattr(su, "match_guids_to_plex", lambda plex, guids: list(guids))
        captured = {}
        monkeypatch.setattr(su, "sync_items_to_collection",
                            lambda plex, items, name, **k: captured.update(name=name, n=len(items)) or len(items))
        total = su.sync_simkl_trending_to_plex(MagicMock())
        assert total == 2
        assert captured["name"] == "Trending on Simkl"


# ---------------------------------------------------------------------------
# App wiring
# ---------------------------------------------------------------------------

class TestWiring:
    def test_sync_inner_wires_discovery(self):
        import app
        import inspect
        src = inspect.getsource(app._sync_inner)
        assert "SYNC_RECOMMENDATIONS" in src
        assert "sync_simkl_trending_to_plex" in src
