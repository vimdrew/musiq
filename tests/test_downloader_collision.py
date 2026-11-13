"""Tests for same artist+title collisions in the download pipeline."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from musiq import downloader


class SameNameCollisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.music = self.tmp / "Music"
        self.album = self.music / "Artist" / "Album"
        self.album.mkdir(parents=True)
        self.existing = self.album / "Artist - Song.mp3"
        self.existing.write_bytes(b"first track")

    def _process(self, video_id, *, force=False, temp_dir=None, tag_error=None):
        if temp_dir is None:
            temp_dir = self.tmp / f"temp-{video_id}"
        temp_dir.mkdir(parents=True, exist_ok=True)
        downloaded = temp_dir / "download.mp3"
        downloaded.write_bytes(b"second track")
        meta = {
            "id": video_id,
            "title": "Song",
            "artist": "Artist",
            "artists": ["Artist"],
            "album": "Album",
            "duration_ms": 1000,
        }

        def history_path(track_id):
            return str(self.existing) if track_id == "v1" else None

        tag_mock = mock.MagicMock()
        if tag_error is not None:
            tag_mock.side_effect = tag_error

        with (
            mock.patch.object(downloader, "music_dir", return_value=self.music),
            mock.patch.object(downloader, "search_song", return_value={"video_id": "yt"}),
            mock.patch.object(downloader, "tempfile") as fake_tempfile,
            mock.patch.object(downloader, "_do_download", return_value=(downloaded, 13)),
            mock.patch.object(downloader, "tag_file", tag_mock),
            mock.patch.object(downloader, "add_download") as add,
            mock.patch.object(downloader, "insert_perf") as perf,
            mock.patch.object(downloader, "get_file_path", side_effect=history_path),
            mock.patch.object(downloader, "track_exists", return_value=False),
        ):
            fake_tempfile.mkdtemp.return_value = str(temp_dir)
            result = downloader.process_track(
                meta, no_itunes=True, no_deezer=True, force=force
            )
        return result, add, perf, temp_dir

    def test_different_video_id_is_saved_as_suffix(self):
        result, add, _, _ = self._process("v2")

        self.assertEqual(result["status"], "downloaded")
        self.assertEqual(self.existing.read_bytes(), b"first track")
        self.assertTrue((self.album / "Artist - Song (2).mp3").is_file())
        self.assertEqual(
            add.call_args.args[-1], str(self.album / "Artist - Song (2).mp3")
        )

    def test_force_still_never_overwrites_a_different_track(self):
        result, add, _, _ = self._process("v2", force=True)

        self.assertEqual(result["status"], "downloaded")
        self.assertEqual(self.existing.read_bytes(), b"first track")
        self.assertTrue((self.album / "Artist - Song (2).mp3").is_file())
        self.assertEqual(
            add.call_args.args[-1], str(self.album / "Artist - Song (2).mp3")
        )

    def test_same_video_id_skips_without_overwriting(self):
        temp_dir = self.tmp / "temp-v1"
        result, add, perf, _ = self._process("v1", temp_dir=temp_dir)

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(self.existing.read_bytes(), b"first track")
        self.assertFalse((self.album / "Artist - Song (2).mp3").exists())
        self.assertFalse(temp_dir.exists())
        self.assertFalse(add.called)
        self.assertEqual(perf.call_args.args[0].status, "skipped")

    def test_same_video_id_with_force_overwrites_in_place(self):
        result, add, _, _ = self._process("v1", force=True)

        self.assertEqual(result["status"], "downloaded")
        self.assertEqual(self.existing.read_bytes(), b"second track")
        self.assertFalse((self.album / "Artist - Song (2).mp3").exists())

    def test_tag_failure_keeps_existing_file_and_removes_part(self):
        result, add, _, _ = self._process(
            "v1", force=True, tag_error=RuntimeError("tagging failed")
        )

        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.existing.read_bytes(), b"first track")
        self.assertFalse((self.album / "Artist - Song.mp3.part").exists())
        self.assertFalse(add.called)

    def test_tag_failure_leaves_no_new_destination(self):
        result, add, _, _ = self._process(
            "v2", tag_error=RuntimeError("tagging failed")
        )

        self.assertEqual(result["status"], "failed")
        self.assertFalse((self.album / "Artist - Song (2).mp3").exists())
        self.assertFalse((self.album / "Artist - Song (2).mp3.part").exists())
        self.assertTrue(self.existing.is_file())
        self.assertFalse(add.called)

    def test_freshly_picked_suffix_is_not_overwritten_by_a_late_file(self):
        """A file that lands on the freshly picked "(2)" name survives.

        The name is free when reserved, but an external writer can put a file
        there before the final placement; the placement must then move on to
        "(3)" instead of clobbering it.
        """
        downloader._reserved_paths.clear()
        late = self.album / "Artist - Song (2).mp3"
        real_copy2 = shutil.copy2

        def copy_and_sneak(src, dst, *args, **kwargs):
            real_copy2(src, dst, *args, **kwargs)
            if Path(dst).name.endswith(".mp3.part"):
                late.write_bytes(b"late arrival")

        with mock.patch.object(downloader.shutil, "copy2", side_effect=copy_and_sneak):
            result, add, _, _ = self._process("v2", temp_dir=self.tmp / "temp-v2")

        self.assertEqual(result["status"], "downloaded")
        self.assertEqual(late.read_bytes(), b"late arrival")
        chosen = self.album / "Artist - Song (3).mp3"
        self.assertEqual(chosen.read_bytes(), b"second track")
        self.assertEqual(add.call_args.args[-1], str(chosen))


if __name__ == "__main__":
    unittest.main()
