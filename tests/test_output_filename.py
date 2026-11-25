"""Output filenames use the primary artist; tags keep every artist.

``process_track`` and ``import_youtube`` join a collaboration into
``"A, B, C"`` for display, but the file on disk must be named after the
primary artist only (the same value the folder uses). The full artist list
still goes into the artist tag. These run the real mutagen FLAC writer on a
temp FLAC and read the tag back.
"""

import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from musiq import downloader, importer
from musiq.tagger import read_id3_tags


def _make_flac(path: Path) -> None:
    """Write a minimal valid FLAC (magic + STREAMINFO) for the tag writer."""
    sample_rate_bits = (44100 << 44) | ((2 - 1) << 41) | ((16 - 1) << 36)
    streaminfo = (
        struct.pack(">HH", 4096, 4096)
        + b"\x00" * 6
        + sample_rate_bits.to_bytes(8, "big")
        + b"\x00" * 16
    )
    path.write_bytes(b"fLaC" + bytes([0x80, 0, 0, len(streaminfo)]) + streaminfo)


class DownloaderPrimaryArtistFilenameTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_outname_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        self.temp_dir = self.tmp / "temp"
        self.temp_dir.mkdir()
        self.downloaded = self.temp_dir / "download.flac"
        _make_flac(self.downloaded)
        downloader._reserved_paths.clear()
        self.addCleanup(downloader._reserved_paths.clear)

    def _process(self):
        meta = {
            "id": "v1",
            "title": "Title",
            "artist": "A, B, C",
            "artists": ["A", "B", "C"],
            "album": "Album",
            "duration_ms": 1000,
        }
        with (
            mock.patch.object(downloader, "music_dir", return_value=self.music),
            mock.patch.object(downloader, "search_song", return_value={"video_id": "yt"}),
            mock.patch.object(
                downloader.tempfile, "mkdtemp", return_value=str(self.temp_dir)
            ),
            mock.patch.object(
                downloader, "_do_download", return_value=(self.downloaded, 13)
            ),
            mock.patch.object(downloader, "add_download") as add,
            mock.patch.object(downloader, "insert_perf"),
            mock.patch.object(downloader, "track_exists", return_value=False),
        ):
            result = downloader.process_track(meta, no_itunes=True, no_deezer=True)
        return result, add

    def test_saved_as_primary_artist_with_full_artist_tag(self):
        result, add = self._process()

        self.assertEqual(result["status"], "downloaded")
        expected = self.music / "A" / "Album" / "A - Title.flac"
        self.assertTrue(expected.is_file())
        self.assertEqual(add.call_args.args[-1], str(expected))
        self.assertEqual(read_id3_tags(expected)["artists"], ["A", "B", "C"])


class ImporterPrimaryArtistFilenameTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_outname_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        self.music.mkdir()
        self.temp_dir = self.tmp / "download"
        self.temp_dir.mkdir()
        self.downloaded = self.temp_dir / "source.flac"
        _make_flac(self.downloaded)
        self.meta = {
            "title": "Title",
            "artist": "A, B, C",
            "artists": ["A", "B", "C"],
            "album": "Album",
            "album_artist": "A, B, C",
            "track_num": 1,
            "disc_num": 1,
            "year": "2024",
            "genre": "",
            "composer": "",
        }

    def _import(self):
        with (
            mock.patch.object(importer, "music_dir", return_value=self.music),
            mock.patch.object(
                importer,
                "resolve_video",
                return_value={"video_id": "v1", "title": "Title", "uploader": "A"},
            ),
            mock.patch.object(importer, "prompt_metadata", return_value=self.meta),
            mock.patch.object(importer, "prompt_artwork", return_value=None),
            mock.patch.object(importer, "_confirm_loop", return_value=(self.meta, None)),
            mock.patch.object(importer, "get_download", return_value=None),
            mock.patch.object(
                importer.tempfile, "mkdtemp", return_value=str(self.temp_dir)
            ),
            mock.patch.object(importer, "_ytm_download", return_value=self.downloaded),
            mock.patch.object(importer, "add_download") as add,
            mock.patch.object(importer, "insert_perf"),
        ):
            result = importer.import_youtube("https://youtube.com/watch?v=v1")
        return result, add

    def test_saved_as_primary_artist_with_full_artist_tag(self):
        result, add = self._import()

        self.assertEqual(result["status"], "downloaded")
        expected = self.music / "A" / "Album" / "A - Title.flac"
        self.assertTrue(expected.is_file())
        self.assertEqual(add.call_args.args[-1], str(expected))
        self.assertEqual(read_id3_tags(expected)["artists"], ["A", "B", "C"])


if __name__ == "__main__":
    unittest.main()
