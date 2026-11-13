"""Tests for iTunes result scoring and match confidence."""

import unittest
from unittest import mock

from musiq import itunes


class ScoreResultTest(unittest.TestCase):
    def _score(self, track, artist, collection=""):
        return itunes._score_result(
            {"trackName": track, "artistName": artist, "collectionName": collection},
            "Song",
            "Artist",
        )

    def test_exact_title_beats_variant(self):
        self.assertGreater(self._score("Song", "Artist"), self._score("Song (feat. X)", "Artist"))

    def test_feat_variant_gets_partial_title_credit(self):
        self.assertGreaterEqual(self._score("Song (feat. X)", "Artist"), 6)

    def test_unrelated_title_gets_no_title_credit(self):
        # Different song, same artist: artist credit only.
        self.assertEqual(self._score("Different Song", "Artist"), 3)

    def test_word_that_merely_starts_with_title_is_not_credited(self):
        self.assertEqual(self._score("Songbird", "Artist"), 3)


class FetchMetadataConfidenceTest(unittest.TestCase):
    def setUp(self):
        # `fetch_metadata` caches by (artist, title, country); these cases
        # deliberately vary the mocked response for the same query.
        itunes._METADATA_CACHE.clear()

    def tearDown(self):
        itunes._METADATA_CACHE.clear()

    def _fetch(self, results):
        resp = mock.Mock()
        resp.raise_for_status = lambda: None
        resp.json = lambda: {"results": results}
        with mock.patch.object(itunes.requests, "get", return_value=resp):
            return itunes.fetch_metadata("Artist", "Song")

    def test_exact_match_scores_one(self):
        meta = self._fetch([
            {"trackName": "Song", "artistName": "Artist", "collectionName": "Album"},
        ])
        self.assertEqual(meta["confidence"], 1.0)

    def test_wrong_title_by_same_artist_is_not_confident(self):
        meta = self._fetch([
            {"trackName": "Other Song", "artistName": "Artist", "collectionName": "Album"},
        ])
        self.assertLess(meta["confidence"], 0.6)

    def test_feat_variant_stays_confident(self):
        meta = self._fetch([
            {"trackName": "Song (feat. Guest)", "artistName": "Artist", "collectionName": "Album"},
        ])
        self.assertGreaterEqual(meta["confidence"], 0.6)

    def test_remix_album_does_not_tank_confidence(self):
        meta = self._fetch([
            {"trackName": "Song (Remix)", "artistName": "Artist", "collectionName": "Song (Remixes)"},
        ])
        self.assertGreaterEqual(meta["confidence"], 0.6)


if __name__ == "__main__":
    unittest.main()
