"""Tests for the `musiq rename-files` command.

The command strips a redundant ``NN - `` track-number prefix from library
filenames. It is a dry run by default, skips a rename whose target already
exists, repoints ``history.file_path`` for files that move, and never touches
the ID3 tags (including the track number).
"""

import io
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

from musiq import cli, history
from musiq.tagger import read_id3_tags, tag_file


def _synth_mp3(path: Path, frames_n: int = 24) -> None:
    """Write a tiny valid MPEG1 Layer3 silent file that eyeD3 can load."""
    header = 0xFFFB9000  # MPEG1 L3, 128kbps, 44100Hz, stereo
    frame = struct.pack(">I", header) + b"\x00" * (417 - 4)
    with open(path, "wb") as fh:
        for _ in range(frames_n):
            fh.write(frame)


class RenameFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_rename_"))
        self.music = self.tmp / "Music"
        self.music.mkdir()
        self.db_dir = self.tmp / "db"
        self.db_dir.mkdir()

        for patcher in (
            mock.patch.object(cli, "_music_dir", return_value=self.music),
            mock.patch.object(history, "DB_DIR", self.db_dir),
            mock.patch.object(history, "DB_PATH", self.db_dir / "history.db"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

        self.out = io.StringIO()
        patch_console = mock.patch.object(
            cli, "console", Console(file=self.out, width=200)
        )
        patch_console.start()
        self.addCleanup(patch_console.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_track(self, album_dir: Path, name: str, track_number: int = 5) -> Path:
        album_dir.mkdir(parents=True, exist_ok=True)
        path = album_dir / name
        _synth_mp3(path)
        tag_file(
            path, title="Title", artist="Artist", album="Album",
            track_number=track_number, year="2020", genre="Rock",
        )
        return path

    def test_dry_run_lists_but_does_not_rename(self):
        album = self.music / "Artist" / "Album"
        old = self._make_track(album, "01 - Artist - Title.mp3")

        cli.rename_files.callback(do_apply=False)

        self.assertTrue(old.exists())
        self.assertIn("Artist - Title.mp3", self.out.getvalue())
        self.assertIn("Dry run", self.out.getvalue())

    def test_apply_strips_prefix_and_keeps_tags(self):
        album = self.music / "Artist" / "Album"
        old = self._make_track(album, "01 - Artist - Title.mp3", track_number=7)
        new = album / "Artist - Title.mp3"
        history.add_download("vid1", "Title", "Artist", "Album", str(old))

        cli.rename_files.callback(do_apply=True)

        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        tags = read_id3_tags(new)
        self.assertEqual(tags["track_num"], 7)
        self.assertEqual(tags["title"], "Title")
        self.assertEqual(history.get_file_path("vid1"), str(new))

    def test_collision_is_skipped(self):
        album = self.music / "Artist" / "Album"
        old = self._make_track(album, "02 - Artist - Clash.mp3")
        existing = self._make_track(album, "Artist - Clash.mp3")
        history.add_download("vid2", "Clash", "Artist", "Album", str(old))

        cli.rename_files.callback(do_apply=True)

        self.assertTrue(old.exists())
        self.assertTrue(existing.exists())
        self.assertIn("Skipped (target exists)", self.out.getvalue())
        self.assertEqual(history.get_file_path("vid2"), str(old))

    def test_non_prefixed_files_and_other_extensions_untouched(self):
        album = self.music / "Artist" / "Album"
        keep = self._make_track(album, "Artist - Keep.mp3")
        note = album / "01 - notes.txt"
        note.write_text("hi")

        cli.rename_files.callback(do_apply=True)

        self.assertTrue(keep.exists())
        self.assertTrue(note.exists())
        self.assertIn("No filenames need", self.out.getvalue())


if __name__ == "__main__":
    unittest.main()
