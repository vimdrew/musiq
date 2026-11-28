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

    def _fetch(self, results, artist="Artist", title="Song", duration_ms=None):
        resp = mock.Mock()
        resp.raise_for_status = lambda: None
        resp.json = lambda: {"results": results}
        with mock.patch.object(itunes.requests, "get", return_value=resp):
            return itunes.fetch_metadata(artist, title, duration_ms=duration_ms)

    def test_duration_filter_rejects_take_on_me_acoustic(self):
        # Source: Take on Me original-like duration (~225s); acoustic is ~185s.
        results = [
            {"trackName": "Take on Me (2017 Acoustic)", "artistName": "a-ha",
             "collectionName": "Take On Me (2017 Acoustic)", "trackTimeMillis": 185000,
             "primaryGenreName": "Pop", "releaseDate": "2017-12-01T00:00:00Z"},
            {"trackName": "Take On Me", "artistName": "a-ha",
             "collectionName": "Hunting High and Low", "trackTimeMillis": 225000,
             "primaryGenreName": "Pop", "releaseDate": "1985-06-01T00:00:00Z"},
        ]
        meta = self._fetch(results, artist="a-ha", title="Take on Me", duration_ms=225000)
        self.assertEqual(meta.get("album"), "Hunting High and Low")

    def test_duration_filter_rejects_blinding_lights_mismatch(self):
        # Source: Blinding Lights ~200s; reject a mismatched-duration candidate.
        results = [
            {"trackName": "Blinding Lights", "artistName": "The Weeknd",
             "collectionName": "Blinding Lights (Remix)", "trackTimeMillis": 240000,
             "primaryGenreName": "R&B/Soul", "releaseDate": "2020-01-01T00:00:00Z"},
            {"trackName": "Blinding Lights", "artistName": "The Weeknd",
             "collectionName": "After Hours", "trackTimeMillis": 200000,
             "primaryGenreName": "R&B/Soul", "releaseDate": "2020-03-20T00:00:00Z"},
        ]
        meta = self._fetch(results, artist="The Weeknd", title="Blinding Lights", duration_ms=200000)
        self.assertEqual(meta.get("album"), "After Hours")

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
