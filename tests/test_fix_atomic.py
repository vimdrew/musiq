"""Tests for atomic audio replacement in `musiq fix`."""

import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

from musiq import cli


class FixAtomicWriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.music = self.tmp / "Music"
        self.track = self.music / "Artist" / "Album" / "Artist - Song.mp3"
        self.track.parent.mkdir(parents=True)
        self.track.write_bytes(b"original audio")
        self.temp_dir = self.tmp / "download"
        self.temp_dir.mkdir()
        self.downloaded = self.temp_dir / "source.mp3"
        self.downloaded.write_bytes(b"new audio")

    def test_tag_failure_keeps_original_file_and_tags(self):
        tags = {"title": "Song", "artist": "Artist", "album": "Album"}

        with (
            mock.patch.object(cli, "console", Console(file=io.StringIO(), width=120)),
            mock.patch.object(cli, "_music_dir", return_value=self.music),
            mock.patch.object(cli, "_select_track", return_value=self.track),
            mock.patch.object(cli.click, "confirm", return_value=True),
            mock.patch.object(cli.click, "prompt", return_value="https://youtu.be/x"),
            mock.patch.object(cli, "read_id3_tags", return_value=tags),
            mock.patch.object(cli, "_build_ydl_opts", return_value={}),
            mock.patch.object(cli, "_ytm_download", return_value=self.downloaded),
            mock.patch.object(
                cli, "rewrite_id3_tags", side_effect=RuntimeError("tagging failed")
            ),
            mock.patch.object(cli.tempfile, "mkdtemp", return_value=str(self.temp_dir)),
        ):
            with self.assertRaises(SystemExit) as raised:
                cli.fix.callback(("song",))

        self.assertEqual(raised.exception.code, 1)
        self.assertEqual(self.track.read_bytes(), b"original audio")
        self.assertFalse(self.track.with_name(self.track.name + ".part").exists())


if __name__ == "__main__":
    unittest.main()
