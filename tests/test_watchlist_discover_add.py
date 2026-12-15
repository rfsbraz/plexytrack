"""Simkl plan-to-watch titles that are not in the Plex library.

They are found through the Plex metadata service by guid, so any title can go
on the Plex watchlist. All titles here are made up.
"""

import json
import os
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

_TMP = tempfile.mkdtemp(prefix="simklarr_wl_discover_")
os.environ.setdefault("SIMKLARR_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("SIMKLARR_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["SIMKLARR_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["SIMKLARR_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from plexapi.exceptions import BadRequest  # noqa: E402

import simkl_utils as su  # noqa: E402

FH = {"simkl-api-key": "k"}
MATCHES = "https://metadata.provider.plex.tv/library/metadata/matches"


def _movie_entry(title, imdb, status="plantowatch"):
    return {"status": status, "movie": {"title": title, "ids": {"imdb": imdb}}}


def _show_entry(title, **ids):
    return {"status": "plantowatch", "show": {"title": title, "ids": ids}}


def _match(plex_guid, kind="movie", title="Found", external=None):
    md = {"guid": plex_guid, "type": kind, "title": title, "year": 2021}
    if external:
        md["Guid"] = [{"id": g} for g in external]
    return {"MediaContainer": {"Metadata": [md]}}


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setattr(su, "DISCOVER_MISS_FILE", str(tmp_path / "misses.json"))
    plex = MagicMock()
    plex.watchlist.return_value = []
    account = MagicMock()
    account.METADATA = "https://metadata.provider.plex.tv"
    account._manuallyLoadXML.side_effect = lambda xml: SimpleNamespace(xml=xml)
    plex.myPlexAccount.return_value = account
    w = SimpleNamespace(plex=plex, account=account, simkl={"movies": [], "shows": []}, library={})
    monkeypatch.setattr(su, "get_simkl_watchlist", lambda h: w.simkl)
    monkeypatch.setattr(su, "find_item_by_guid", lambda p, g: w.library.get(g))
    monkeypatch.setattr(su, "add_items_to_simkl_list", lambda *a, **k: None)
    return w


def _sync(w, **kwargs):
    return su.sync_watchlist_plex_simkl(w.plex, FH, **kwargs)


def test_title_not_in_the_library_is_added_through_the_metadata_match(world):
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]
    world.account.query.return_value = _match("plex://movie/aaa111", external=["imdb://tt9100001"])

    assert _sync(world) == (0, 1)

    args, kwargs = world.account.query.call_args
    assert args[0] == MATCHES
    assert kwargs["params"] == {"type": 1, "guid": "imdb://tt9100001", "includeGuids": 1}
    (added,), _ = world.account.addToWatchlist.call_args
    assert 'guid="plex://movie/aaa111"' in added[0].xml


def test_library_item_is_used_without_a_lookup(world):
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]
    library_item = MagicMock()
    world.library = {"imdb://tt9100001": library_item}

    assert _sync(world) == (0, 1)

    world.account.query.assert_not_called()
    world.account.addToWatchlist.assert_called_once_with([library_item])


def test_show_uses_the_show_type_and_falls_back_to_the_next_id(world):
    world.simkl["shows"] = [_show_entry("Glass Orchard", imdb="tt9100002", tmdb=9200)]
    world.account.query.side_effect = [
        {"MediaContainer": {}},
        _match("plex://show/bbb222", "show", external=["tmdb://9200"]),
    ]

    assert _sync(world) == (0, 1)

    params = [c.kwargs["params"] for c in world.account.query.call_args_list]
    assert params == [
        {"type": 2, "guid": "imdb://tt9100002", "includeGuids": 1},
        {"type": 2, "guid": "tmdb://9200", "includeGuids": 1},
    ]


def test_title_without_a_match_is_skipped_and_the_rest_still_added(world):
    world.simkl["movies"] = [_movie_entry("Nowhere Film", "tt9100003"), _movie_entry("Harbor Lights", "tt9100001")]
    world.account.query.side_effect = [
        {"MediaContainer": {}},
        _match("plex://movie/aaa111", external=["imdb://tt9100001"]),
    ]

    assert _sync(world) == (0, 1)


def test_match_for_a_different_title_is_rejected(world):
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]
    world.account.query.return_value = _match("plex://movie/zzz999", external=["imdb://tt0000000"])

    assert _sync(world) == (0, 0)
    world.account.addToWatchlist.assert_not_called()


def test_match_of_the_wrong_type_is_rejected(world):
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]
    world.account.query.return_value = _match("plex://show/zzz999", "show", external=["imdb://tt9100001"])

    assert _sync(world) == (0, 0)


def test_anime_only_ids_are_not_looked_up(world):
    world.simkl["shows"] = [_show_entry("Paper Lanterns", anidb=99001)]

    assert _sync(world) == (0, 0)
    world.account.query.assert_not_called()


def test_lookup_stops_on_a_rate_limit(world):
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001"), _movie_entry("Other Film", "tt9100004")]
    world.account.query.side_effect = BadRequest("(429) too_many_requests")

    assert _sync(world) == (0, 0)
    assert world.account.query.call_count == 1


def test_add_stops_on_a_rate_limit_and_skips_titles_already_on_the_watchlist(world):
    world.simkl["movies"] = [
        _movie_entry("Harbor Lights", "tt9100001"),
        _movie_entry("Other Film", "tt9100004"),
        _movie_entry("Third Film", "tt9100005"),
    ]
    world.account.query.side_effect = [
        _match("plex://movie/a1", external=["imdb://tt9100001"]),
        _match("plex://movie/a2", external=["imdb://tt9100004"]),
        _match("plex://movie/a3", external=["imdb://tt9100005"]),
    ]
    world.account.addToWatchlist.side_effect = [BadRequest('"Harbor Lights" is already on the watchlist'), BadRequest("(429) slow down")]

    assert _sync(world) == (0, 0)
    assert world.account.addToWatchlist.call_count == 2


def test_titles_already_on_both_lists_are_not_looked_up(world):
    on_plex = MagicMock()
    on_plex.type = "movie"
    on_plex.guids = [SimpleNamespace(id="imdb://tt9100001")]
    world.plex.watchlist.return_value = [on_plex]
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]

    assert _sync(world, direction="service_to_plex") == (0, 0)
    world.account.query.assert_not_called()


def test_plex_to_service_does_no_lookup(world):
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]

    assert _sync(world, direction="plex_to_service") == (0, 0)
    world.account.query.assert_not_called()


def _body_world(world, tmp_path, monkeypatch):
    monkeypatch.setattr(su, "DISCOVER_MISS_FILE", str(tmp_path / "misses.json"))
    return world


@pytest.mark.parametrize("body", [None, "not json at all", [], 5])
def test_an_empty_or_non_json_body_skips_the_title_and_the_rest_still_added(world, tmp_path, monkeypatch, body):
    _body_world(world, tmp_path, monkeypatch)
    world.simkl["movies"] = [_movie_entry("Nowhere Film", "tt9100003"), _movie_entry("Harbor Lights", "tt9100001")]
    world.account.query.side_effect = [body, _match("plex://movie/aaa111", external=["imdb://tt9100001"])]

    assert _sync(world) == (0, 1)


@pytest.mark.parametrize("guids", [None, []])
def test_a_match_without_a_guid_list_is_rejected(world, tmp_path, monkeypatch, guids):
    _body_world(world, tmp_path, monkeypatch)
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]
    md = {"guid": "plex://movie/zzz999", "type": "movie", "title": "Other", "year": 2021}
    if guids is not None:
        md["Guid"] = guids
    world.account.query.return_value = {"MediaContainer": {"Metadata": [md]}}

    assert _sync(world) == (0, 0)
    world.account.addToWatchlist.assert_not_called()


def test_a_rate_limit_during_lookups_adds_nothing_even_for_titles_found_earlier(world, tmp_path, monkeypatch):
    _body_world(world, tmp_path, monkeypatch)
    in_library = MagicMock()
    world.library = {"imdb://tt9100001": in_library}
    world.simkl["movies"] = [
        _movie_entry("Harbor Lights", "tt9100001"),
        _movie_entry("Other Film", "tt9100004"),
        _movie_entry("Third Film", "tt9100005"),
    ]
    world.account.query.side_effect = [
        _match("plex://movie/a2", external=["imdb://tt9100004"]),
        BadRequest("(429) slow down"),
    ]

    assert _sync(world) == (0, 0)
    world.account.addToWatchlist.assert_not_called()


class TestMissCache:
    def _entry_world(self, world, tmp_path, monkeypatch):
        path = tmp_path / "misses.json"
        monkeypatch.setattr(su, "DISCOVER_MISS_FILE", str(path))
        world.simkl["movies"] = [_movie_entry("Nowhere Film", "tt9100003")]
        return path

    def test_the_cache_lives_in_the_state_folder(self):
        assert su.DISCOVER_MISS_FILE == os.path.join(su.STATE_DIR, "plex_discover_misses.json")

    def test_an_unmatched_title_is_looked_up_once_then_skipped(self, world, tmp_path, monkeypatch):
        path = self._entry_world(world, tmp_path, monkeypatch)
        world.account.query.return_value = {"MediaContainer": {}}

        _sync(world)
        assert world.account.query.call_count == 1
        assert "imdb://tt9100003" in path.read_text()

        _sync(world)
        assert world.account.query.call_count == 1

    def test_an_expired_miss_is_looked_up_again(self, world, tmp_path, monkeypatch):
        path = self._entry_world(world, tmp_path, monkeypatch)
        eight_days_ago = time.time() - 8 * 24 * 3600
        path.write_text(json.dumps({"movie:imdb://tt9100003": eight_days_ago}))
        world.account.query.return_value = {"MediaContainer": {}}

        _sync(world)

        assert world.account.query.call_count == 1
        assert json.loads(path.read_text())["movie:imdb://tt9100003"] > eight_days_ago

    def test_a_recent_miss_is_not_looked_up(self, world, tmp_path, monkeypatch):
        path = self._entry_world(world, tmp_path, monkeypatch)
        path.write_text(json.dumps({"movie:imdb://tt9100003": time.time() - 24 * 3600}))

        _sync(world)

        world.account.query.assert_not_called()

    def test_errors_and_bad_bodies_are_not_cached(self, world, tmp_path, monkeypatch):
        path = self._entry_world(world, tmp_path, monkeypatch)
        world.account.query.side_effect = [BadRequest("(500) boom"), None]

        _sync(world)
        _sync(world)

        assert world.account.query.call_count == 2
        assert not path.exists()

    def test_a_corrupt_cache_file_is_ignored(self, world, tmp_path, monkeypatch):
        path = self._entry_world(world, tmp_path, monkeypatch)
        path.write_text("{not json")
        world.account.query.return_value = {"MediaContainer": {}}

        _sync(world)

        assert world.account.query.call_count == 1


@pytest.mark.parametrize("member", [None, "text", 5, []])
def test_a_metadata_member_that_is_not_an_object_is_skipped(world, tmp_path, monkeypatch, member):
    _body_world(world, tmp_path, monkeypatch)
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]
    good = _match("plex://movie/aaa111", external=["imdb://tt9100001"])["MediaContainer"]["Metadata"][0]
    world.account.query.return_value = {"MediaContainer": {"Metadata": [member, good]}}

    assert _sync(world) == (0, 1)


@pytest.mark.parametrize("member", [None, "text", 5, []])
def test_a_guid_member_that_is_not_an_object_is_skipped(world, tmp_path, monkeypatch, member):
    _body_world(world, tmp_path, monkeypatch)
    world.simkl["movies"] = [_movie_entry("Harbor Lights", "tt9100001")]
    md = {"guid": "plex://movie/aaa111", "type": "movie", "title": "Found", "year": 2021}
    md["Guid"] = [member, {"id": "imdb://tt9100001"}]
    world.account.query.return_value = {"MediaContainer": {"Metadata": [md]}}

    assert _sync(world) == (0, 1)
