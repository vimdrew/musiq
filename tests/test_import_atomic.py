"""Tests for atomic destination writes in the YouTube importer."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from musiq import importer


class ImportAtomicWriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.music = self.tmp / "Music"
        self.music.mkdir()
        self.temp_dir = self.tmp / "download"
        self.temp_dir.mkdir()
        self.downloaded = self.temp_dir / "source.flac"
        self.downloaded.write_bytes(b"new audio")
        self.meta = {
            "title": "Song",
            "artist": "Artist",
            "artists": ["Artist"],
            "album": "Album",
            "album_artist": "Artist",
            "track_num": 1,
            "disc_num": 1,
            "year": "2024",
            "genre": "",
            "composer": "",
        }

    def test_tag_failure_leaves_no_destination_or_part_file(self):
        destination = self.music / "Artist" / "Album" / "Artist - Song.flac"

        with (
            mock.patch.object(importer, "music_dir", return_value=self.music),
            mock.patch.object(
                importer, "resolve_video",
                return_value={"video_id": "v1", "title": "Song", "uploader": "Artist"},
            ),
            mock.patch.object(importer, "prompt_metadata", return_value=self.meta),
            mock.patch.object(importer, "prompt_artwork", return_value=None),
            mock.patch.object(importer, "_confirm_loop", return_value=(self.meta, None)),
            mock.patch.object(importer, "get_download", return_value=None),
            mock.patch.object(importer.tempfile, "mkdtemp", return_value=str(self.temp_dir)),
            mock.patch.object(importer, "_ytm_download", return_value=self.downloaded),
            mock.patch.object(
                importer, "rewrite_id3_tags", side_effect=RuntimeError("tagging failed")
            ),
            mock.patch.object(importer, "add_download") as add,
            mock.patch.object(importer, "insert_perf"),
        ):
            result = importer.import_youtube("https://youtube.com/watch?v=v1")

        self.assertEqual(result["status"], "failed")
        self.assertFalse(destination.exists())
        self.assertFalse(destination.with_name(destination.name + ".part").exists())
        self.assertFalse(add.called)


if __name__ == "__main__":
    unittest.main()
