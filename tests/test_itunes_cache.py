"""Session cache for iTunes metadata lookups.

Album batches and parallel download workers ask iTunes for the same
(artist, title) more than once, and the catalog answer can't change within
a run, so ``fetch_metadata`` remembers it. The country is part of the key
because it changes what the API returns.
"""

import os
import unittest
from unittest import mock

from musiq import itunes


def _resp(payload: dict):
    class _R:
        def raise_for_status(self):
            pass

        def json(self):
            return payload

    return _R()


_RESULT = {
    "results": [
        {
            "trackName": "Song",
            "artistName": "NewDad",
            "collectionName": "Madra",
            "artworkUrl100": "https://itunes/100x100.jpg",
            "primaryGenreName": "Alternative",
            "releaseDate": "2024-01-01T00:00:00Z",
        }
    ]
}


class ITunesCacheTest(unittest.TestCase):
    def setUp(self):
        itunes._METADATA_CACHE.clear()

    def tearDown(self):
        itunes._METADATA_CACHE.clear()

    def test_repeated_lookup_hits_cache(self):
        with mock.patch("musiq.itunes.requests.get", return_value=_resp(_RESULT)) as get:
            first = itunes.fetch_metadata("NewDad", "Song")
            second = itunes.fetch_metadata("NewDad", "Song")

        self.assertEqual(get.call_count, 1)
        self.assertEqual(first["album"], "Madra")
        self.assertEqual(second, first)

    def test_cache_is_keyed_by_country(self):
        with mock.patch("musiq.itunes.requests.get", return_value=_resp(_RESULT)) as get:
            itunes.fetch_metadata("NewDad", "Song")
            with mock.patch.dict(os.environ, {"MUSIQ_ITUNES_COUNTRY": "GB"}):
                itunes.fetch_metadata("NewDad", "Song")

        self.assertEqual(get.call_count, 2)

    def test_cached_dict_is_not_shared_with_callers(self):
        with mock.patch("musiq.itunes.requests.get", return_value=_resp(_RESULT)):
            first = itunes.fetch_metadata("NewDad", "Song")
            first["genre"] = "Mutated"
            second = itunes.fetch_metadata("NewDad", "Song")

        self.assertEqual(second["genre"], "Alternative")

    def test_http_error_degrades_to_empty_metadata(self):
        class _Err:
            def raise_for_status(self):
                raise RuntimeError("429 Too Many Requests")

            def json(self):
                return {}

        with mock.patch("musiq.itunes.requests.get", return_value=_Err()):
            meta = itunes.fetch_metadata("NewDad", "Song")

        self.assertEqual(meta["confidence"], 0.0)
        self.assertEqual(meta["album"], "")


if __name__ == "__main__":
    unittest.main()
