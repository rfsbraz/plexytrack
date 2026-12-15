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

# Plex guid -> rating Simkl holds for it, and the kind of Plex item it belongs to
EXPECTED = {
    "imdb://tt9000001": (8.0, "movie"),
    "imdb://tt9000002": (6.0, "movie"),
    "imdb://tt9100001": (9.0, "show"),
    "tvdb://8102": (5.0, "show"),
    "anidb://66001": (10.0, "show"),
    "imdb://tt9200002": (7.0, "show"),
}


def _plex(kind):
    item = MagicMock()
    item.type = kind
    item.userRating = None
    return item


@pytest.fixture(autouse=True)
def readable_plex(monkeypatch):
    """These tests use a mock Plex, so give it a library that reads fine."""
    monkeypatch.setattr(su, "refresh_guid_index", lambda plex: {"plex://movie/1": object()})


@pytest.fixture
def simkl(monkeypatch):
    calls = []

    def fake(method, endpoint, headers, **kwargs):
        calls.append((method, endpoint))
        resp = MagicMock(content=b"{}")
        kind = endpoint.split("/")[3] if endpoint.count("/") >= 3 else None
        resp.json.return_value = {kind: RESPONSE[kind]} if kind in RESPONSE else RESPONSE
        return resp

    monkeypatch.setattr(su, "simkl_request", fake)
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


def test_ratings_are_fetched_one_type_at_a_time(simkl):
    su.fetch_simkl_ratings({})

    every = ",".join(str(n) for n in range(1, 11))
    assert simkl == [
        ("GET", f"/sync/ratings/movies/{every}"),
        ("GET", f"/sync/ratings/shows/{every}"),
        ("GET", f"/sync/ratings/anime/{every}"),
    ]


def test_a_failed_type_raises_in_strict_mode_and_is_skipped_otherwise(monkeypatch):
    def fake(method, endpoint, headers, **kwargs):
        if "/anime/" in endpoint:
            raise RuntimeError("down")
        resp = MagicMock(content=b"{}")
        kind = endpoint.split("/")[3]
        resp.json.return_value = {kind: RESPONSE[kind]}
        return resp

    monkeypatch.setattr(su, "simkl_request", fake)

    with pytest.raises(RuntimeError):
        su.fetch_simkl_ratings({}, strict=True)
    assert len(su.fetch_simkl_ratings({})) == 6


def test_ratings_are_applied_to_matching_plex_items(simkl, monkeypatch):
    library = {guid: _plex(kind) for guid, (_, kind) in EXPECTED.items()}
    monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: library.get(guid))

    su.apply_simkl_ratings(MagicMock(), {})

    for guid, (rating, _) in EXPECTED.items():
        library[guid].rate.assert_called_once_with(rating)


def test_unrated_items_are_not_rated(simkl, monkeypatch):
    asked = []
    unrated = {"imdb://tt9000003": "movie", "tvdb://8103": "show"}
    library = {g: _plex(k) for g, k in unrated.items()}
    monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: asked.append(guid) or library.get(guid))

    su.apply_simkl_ratings(MagicMock(), {})

    assert not set(unrated) & set(asked)
    for item in library.values():
        item.rate.assert_not_called()


def test_a_response_without_rows_rates_nothing(monkeypatch):
    resp = MagicMock(content=b"{}")
    resp.json.return_value = {}
    monkeypatch.setattr(su, "simkl_request", lambda *a, **k: resp)

    assert su.fetch_simkl_ratings({}) == []


def _fetch(monkeypatch, payload):
    resp = MagicMock(content=b"{}")
    resp.json.return_value = payload
    monkeypatch.setattr(su, "simkl_request", lambda *a, **k: resp)
    return su.fetch_simkl_ratings({})


class TestPlexItemTypeMustMatch:
    def _apply(self, monkeypatch, row, library):
        ratings = _fetch(monkeypatch, row)
        monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: library.get(guid))
        su.apply_simkl_ratings(MagicMock(), {}, ratings)

    def test_an_anime_row_does_not_rate_a_movie_with_the_same_tvdb_id(self, monkeypatch):
        movie = _plex("movie")
        row = {"anime": [{"user_rating": 9, "show": {"title": "Tidewater Club", "ids": {"tvdb": "555"}}}]}

        self._apply(monkeypatch, row, {"tvdb://555": movie})

        movie.rate.assert_not_called()

    def test_an_anime_row_rates_the_show_with_that_id(self, monkeypatch):
        show = _plex("show")
        row = {"anime": [{"user_rating": 9, "show": {"title": "Tidewater Club", "ids": {"tvdb": "555"}}}]}

        self._apply(monkeypatch, row, {"tvdb://555": show})

        show.rate.assert_called_once_with(9.0)

    def test_a_movie_row_does_not_rate_a_show_with_the_same_tmdb_id(self, monkeypatch):
        show = _plex("show")
        row = {"movies": [{"user_rating": 7, "movie": {"title": "Salt Lines", "ids": {"tmdb": "5501"}}}]}

        self._apply(monkeypatch, row, {"tmdb://5501": show})

        show.rate.assert_not_called()

    def test_an_anime_movie_rates_the_plex_movie(self, monkeypatch):
        movie = _plex("movie")
        row = {"anime": [{"anime_type": "movie", "user_rating": 8, "show": {"title": "Lantern Film", "ids": {"tvdb": "556"}}}]}

        self._apply(monkeypatch, row, {"tvdb://556": movie})

        movie.rate.assert_called_once_with(8.0)

    def test_a_later_id_can_match_when_the_first_one_is_the_wrong_type(self, monkeypatch):
        show = _plex("show")
        row = {"shows": [{"user_rating": 6, "show": {"title": "River Atlas", "ids": {"tmdb": "5502", "tvdb": "8502"}}}]}

        self._apply(monkeypatch, row, {"tmdb://5502": _plex("movie"), "tvdb://8502": show})

        show.rate.assert_called_once_with(6.0)


class TestZeroAndMissingData:
    def test_a_rating_of_zero_is_the_same_as_no_rating(self, monkeypatch):
        ratings = _fetch(monkeypatch, {"movies": [{"user_rating": 0, "movie": {"ids": {"imdb": "tt9000009"}}}]})
        movie = _plex("movie")
        monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: movie)

        su.apply_simkl_ratings(MagicMock(), {}, ratings)

        assert ratings[0]["rating"] is None
        movie.rate.assert_not_called()

    @pytest.mark.parametrize("payload", [
        {"movies": None, "shows": None, "anime": None},
        {"anime": None},
        {"movies": [None, {"user_rating": 5, "movie": None}], "shows": [{"user_rating": 5, "show": None}]},
        {"shows": [{"user_rating": 5}], "anime": [{"user_rating": 5, "show": "text"}]},
        [],
        None,
    ])
    def test_null_lists_rows_and_media_do_not_crash(self, monkeypatch, payload):
        ratings = _fetch(monkeypatch, payload)
        monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: None)

        su.apply_simkl_ratings(MagicMock(), {}, ratings)


class TestEveryTypeMustBeReadBeforeApplying:
    def _serve(self, monkeypatch, failing=(), payloads=None):
        def fake(method, endpoint, headers, **kwargs):
            kind = endpoint.split("/")[3]
            if kind in failing:
                raise RuntimeError("down")
            resp = MagicMock(content=b"{}")
            resp.json.return_value = (payloads or {}).get(kind, {kind: RESPONSE[kind]})
            return resp

        monkeypatch.setattr(su, "simkl_request", fake)

    def test_a_failed_type_makes_apply_report_failure_and_rate_nothing(self, monkeypatch):
        self._serve(monkeypatch, failing=("anime",))
        library = {guid: _plex(kind) for guid, (_, kind) in EXPECTED.items()}
        monkeypatch.setattr(su, "find_item_by_guid", lambda plex, guid: library.get(guid))

        assert su.apply_simkl_ratings(MagicMock(), {}) is False

        for item in library.values():
            item.rate.assert_not_called()

    def test_a_payload_that_is_not_a_dict_skips_only_that_type(self, monkeypatch):
        self._serve(monkeypatch, payloads={"movies": [], "anime": None})

        items = su.fetch_simkl_ratings({})

        assert sorted(i["ids"]["simkl"] for i in items) == [9101, 9102, 9103]
