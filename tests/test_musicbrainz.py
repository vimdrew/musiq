"""MusicBrainz session cache and download join cap.

MusicBrainz answers for a given recording/album resource can't change
within a run, so successful responses are memoised and repeated lookups
skip both the network and the 1 req/s spacing gate. The download path only
waits a bounded time for the advisory MusicBrainz confirmation, so a slow
lookup is dropped instead of delaying tagging.
"""

import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from musiq import downloader, musicbrainz


def _resp(payload: dict, status: int = 200):
    class _R:
        status_code = status

        def json(self):
            return payload

    return _R()


_ISRC_PAYLOAD = {
    "recordings": [{"id": "REC1", "title": "Song", "length": 1000, "tags": []}]
}
_RELEASES_PAYLOAD = {
    "releases": [
        {"title": "Album", "release-group": {"title": "Album", "primary-type": "Album"}}
    ]
}
_SEARCH_PAYLOAD = {
    "recordings": [
        {
            "id": "REC1",
            "title": "Song",
            "releases": [
                {
                    "title": "Album",
                    "status": "Official",
                    "release-group": {
                        "title": "Album",
                        "primary-type": "Album",
                        "first-release-date": "2020-01-01",
                    },
                }
            ],
        }
    ]
}


def _routing_get(calls: list[str]):
    def _get(url: str, **_kwargs):
        calls.append(url)
        if url.endswith("/recording"):
            return _resp(_SEARCH_PAYLOAD)
        if "/recording/" in url:
            return _resp(_RELEASES_PAYLOAD)
        if "/isrc/" in url:
            return _resp(_ISRC_PAYLOAD)
        return _resp({}, 404)

    return _get


class MusicBrainzCacheTest(unittest.TestCase):
    def setUp(self):
        musicbrainz._RESPONSE_CACHE.clear()
        # Skip the real 1 req/s spacing gate; it isn't what these tests probe.
        self._spacing = mock.patch.object(musicbrainz, "_MIN_SPACING_SEC", 0.0)
        self._spacing.start()

    def tearDown(self):
        self._spacing.stop()
        musicbrainz._RESPONSE_CACHE.clear()

    def test_repeated_isrc_confirmation_is_cached(self):
        calls: list[str] = []
        with mock.patch.object(musicbrainz.requests, "get", side_effect=_routing_get(calls)):
            first = musicbrainz.confirm_metadata("US123", "Song", "Album")
            second = musicbrainz.confirm_metadata("US123", "Song", "Album")

        # First call: ISRC + recording. Second call: both from cache.
        self.assertEqual(len(calls), 2)
        self.assertEqual(first, second)
        self.assertTrue(second["found"])

    def test_repeated_recording_metadata_is_cached(self):
        calls: list[str] = []
        with mock.patch.object(musicbrainz.requests, "get", side_effect=_routing_get(calls)):
            first = musicbrainz.recording_metadata("Artist", "Song", "Album")
            second = musicbrainz.recording_metadata("Artist", "Song", "Album")

        self.assertEqual(len(calls), 1)
        self.assertEqual(first, second)
        self.assertEqual(second["album"], "Album")

    def test_failed_lookup_is_not_cached(self):
        calls: list[str] = []
        state = {"status": 404}

        def _get(url: str, **_kwargs):
            calls.append(url)
            if state["status"] == 404:
                return _resp({}, 404)
            return _resp(_ISRC_PAYLOAD)

        with mock.patch.object(musicbrainz.requests, "get", side_effect=_get):
            missed = musicbrainz.confirm_metadata("US123", "Song", "Album")
            state["status"] = 200
            found = musicbrainz.confirm_metadata("US123", "Song", "Album")

        self.assertFalse(missed["found"])
        self.assertTrue(found["found"])
        self.assertEqual(len(calls), 3)  # 404, then ISRC + recording


class MusicBrainzJoinTimeoutTest(unittest.TestCase):
    def test_join_timeout_is_capped_at_two_seconds(self):
        self.assertEqual(downloader._MB_JOIN_TIMEOUT, 2.0)

    def test_slow_confirmation_does_not_block_tagging(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        music = tmp / "Music"
        album = music / "Artist" / "Album"
        album.mkdir(parents=True)
        temp_dir = tmp / "temp"
        temp_dir.mkdir()
        downloaded = temp_dir / "download.mp3"
        downloaded.write_bytes(b"audio")

        meta = {
            "id": "v1",
            "title": "Song",
            "artist": "Artist",
            "artists": ["Artist"],
            "album": "Album",
            "duration_ms": 1000,
            "isrc": "US1234567890",
        }

        started = threading.Event()
        release = threading.Event()

        def slow_confirm(*_args, **_kwargs):
            started.set()
            release.wait(timeout=10)

        try:
            with (
                mock.patch.object(downloader, "music_dir", return_value=music),
                mock.patch.object(downloader, "search_song", return_value={"video_id": "yt"}),
                mock.patch.object(downloader, "tempfile") as fake_tempfile,
                mock.patch.object(downloader, "_do_download", return_value=(downloaded, 4)),
                mock.patch.object(downloader, "tag_file", mock.MagicMock()),
                mock.patch.object(downloader, "add_download"),
                mock.patch.object(downloader, "insert_perf"),
                mock.patch.object(downloader, "track_exists", return_value=False),
                mock.patch("musiq.musicbrainz.confirm_and_log", side_effect=slow_confirm),
            ):
                fake_tempfile.mkdtemp.return_value = str(temp_dir)
                start = time.monotonic()
                result = downloader.process_track(meta, no_itunes=True, no_deezer=True)
                elapsed = time.monotonic() - start
        finally:
            release.set()

        self.assertEqual(result["status"], "downloaded")
        self.assertTrue(started.is_set())
        self.assertLess(elapsed, downloader._MB_JOIN_TIMEOUT + 0.5)


if __name__ == "__main__":
    unittest.main()
