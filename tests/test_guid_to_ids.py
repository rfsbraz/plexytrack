import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from utils import guid_to_ids  # noqa: E402


@pytest.mark.parametrize("guid", ["imdb://", "tmdb://", "tvdb://", "anidb://", "tmdb://abc", "tvdb:// "])
def test_bare_or_non_numeric_guid_returns_no_ids(guid):
    assert guid_to_ids(guid) == {}


def test_valid_guids_still_convert():
    assert guid_to_ids("imdb://tt1") == {"imdb": "tt1"}
    assert guid_to_ids("tmdb://5") == {"tmdb": 5}
    assert guid_to_ids("tvdb://6") == {"tvdb": 6}
    assert guid_to_ids("anidb://7") == {"anidb": 7}
    assert guid_to_ids(("tmdb://5", "ep")) == {"tmdb": 5}
