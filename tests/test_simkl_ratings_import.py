"""Simkl ratings import (Simkl to Plex).

The response below follows Simkl's documented shape for GET /sync/ratings: each
row is the full watchlist entry, with the score in user_rating and the ids
inside movie or show. Anime rows are in their own anime list and also use show.
All titles and ids are made up.
"""

import os
import sys
import tempfile
from unittest.mock import MagicMock

_TMP = tempfile.mkdtemp(prefix="simklarr_ratings_")
os.environ.setdefault("SIMKLARR_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("SIMKLARR_STATE_DIR", os.path.join(_TMP, "state"))
os.makedirs(os.environ["SIMKLARR_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["SIMKLARR_STATE_DIR"], exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

import simkl_utils as su  # noqa: E402

RESPONSE = {
    "movies": [
        {
            "last_watched_at": "2025-03-01T20:00:00Z",
            "user_rated_at": "2025-03-01T21:00:00Z",
            "user_rating": 8,
            "status": "completed",
            "movie": {"title": "Moonfall Harbor", "year": 2020, "ids": {"simkl": 9001, "imdb": "tt9000001", "tmdb": "7001"}},
        },
        {
            "user_rated_at": "2025-04-02T21:00:00Z",
            "user_rating": 6,
            "status": "completed",
            "movie": {"title": "Quiet Engines", "year": 2018, "ids": {"simkl": 9002, "imdb": "tt9000002"}},
        },
        {
            "user_rated_at": None,
            "user_rating": None,
            "status": "plantowatch",
            "movie": {"title": "Paper Kites", "year": 2022, "ids": {"simkl": 9003, "imdb": "tt9000003"}},
        },
    ],
    "shows": [
        {
            "last_watched_at": "2025-05-01T20:00:00Z",
            "user_rated_at": "2025-05-01T21:00:00Z",
            "user_rating": 9,
            "status": "watching",
            "show": {"title": "River Atlas", "year": 2019, "ids": {"simkl": 9101, "imdb": "tt9100001", "tvdb": "8101"}},
        },
        {
            "user_rating": 5,
            "user_rated_at": "2025-06-01T21:00:00Z",
            "status": "dropped",
            "show": {"title": "Glass Orchard", "year": 2016, "ids": {"simkl": 9102, "tvdb": "8102"}},
        },
        {
            "user_rating": None,
            "status": "plantowatch",
            "show": {"title": "Salt Lines", "year": 2023, "ids": {"simkl": 9103, "tvdb": "8103"}},
        },
    ],
    "anime": [
        {
            "user_rated_at": "2025-07-01T21:00:00Z",
            "user_rating": 10,
            "status": "completed",
            "show": {"title": "Paper Lanterns", "year": 2011, "ids": {"simkl": 9201, "mal": "77001", "anidb": "66001"}},
        },
        {
            "user_rated_at": "2025-07-02T21:00:00Z",
            "user_rating": 7,
            "status": "completed",
            "show": {"title": "Tidewater Club", "year": 2014, "ids": {"simkl": 9202, "imdb": "tt9200002", "mal": "77002"}},
        },
        {
            "user_rating": None,
            "status": "plantowatch",
            "show": {"title": "Lantern Row", "year": 2024, "ids": {"simkl": 9203, "mal": "77003"}},
        },
    ],
}

# Plex guid -> (title, rating Simkl holds for it)
EXPECTED = {
    "imdb://tt9000001": 8.0,
    "imdb://tt9000002": 6.0,
    "imdb://tt9100001": 9.0,
    "tvdb://8102": 5.0,
    "anidb://66001": 10.0,
    "imdb://tt9200002": 7.0,
}


@pytest.fixture
def simkl(monkeypatch):
    resp = MagicMock(content=b"{}")
    resp.json.return_value = RESPONSE
    calls = []
    monkeypatch.setattr(su, "simkl_request", lambda *a, **k: calls.append(a) or resp)
    return calls


def test_every_rated_item_is_parsed_with_its_rating(simkl):
    items = su.fetch_simkl_ratings({})

    rated = {(i["type"], i["ids"].get("simkl")): i["rating"] for i in items if i["rating"] is not None}
    assert rated == {
        ("movie", 9001): 8,
        ("movie", 9002): 6,
        ("show", 9101): 9,
        ("show", 9102): 5,
        ("show", 9201): 10,
        ("show", 9202): 7,
    }


def test_anime_rows_are_read(simkl):
    items = su.fetch_simkl_ratings({})

    anime = [i for i in items if i["ids"].get("mal")]
    assert sorted(i["ids"]["simkl"] for i in anime) == [9201, 9202, 9203]


def test_ratings_are_applied_to_matching_plex_items(simkl, monkeypatch):
    library = {guid: MagicMock() for guid in EXPECTED}
    monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: library.get(guid))

    su.apply_simkl_ratings(MagicMock(), {})

    for guid, rating in EXPECTED.items():
        library[guid].rate.assert_called_once_with(rating)


def test_unrated_items_are_not_rated(simkl, monkeypatch):
    asked = []
    unrated = {"imdb://tt9000003", "tvdb://8103"}
    library = {g: MagicMock() for g in unrated}
    monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: asked.append(guid) or library.get(guid))

    su.apply_simkl_ratings(MagicMock(), {})

    assert not unrated & set(asked)
    for item in library.values():
        item.rate.assert_not_called()


def test_a_response_without_rows_rates_nothing(monkeypatch):
    resp = MagicMock(content=b"{}")
    resp.json.return_value = {}
    monkeypatch.setattr(su, "simkl_request", lambda *a, **k: resp)

    assert su.fetch_simkl_ratings({}) == []
