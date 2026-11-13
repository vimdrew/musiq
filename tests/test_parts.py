"""Tests for stale ``.part`` cleanup."""

import io
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from click.testing import CliRunner
from rich.console import Console

from musiq import parts
from musiq.cli import cli
from musiq.parts import clean_parts, find_stale_parts, is_stale_part


class StalePartsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.music = self.tmp / "music"
        self.music.mkdir()
        self.outside = self.tmp / "outside"
        self.outside.mkdir()
        self.out = io.StringIO()

    def _make(self, path: Path, *, age_seconds: float = 7200, size: int = 10) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
        mtime = time.time() - age_seconds
        os.utime(path, (mtime, mtime))
        return path

    def _clean(self, *, auto_yes=True, confirm_return=False, min_age_seconds=3600):
        with (
            mock.patch.object(parts, "console", Console(file=self.out, width=120)),
            mock.patch.object(
                parts.click, "confirm", return_value=confirm_return
            ) as confirm,
        ):
            result = clean_parts(
                self.music,
                min_age_seconds=min_age_seconds,
                auto_yes=auto_yes,
            )
        return result, confirm

    # ── matching ──────────────────────────────────────────────────────
    def test_old_part_is_found(self):
        old = self._make(self.music / "Artist" / "Album" / "song.mp3.part")

        self.assertEqual(find_stale_parts(self.music), [old])

    def test_recent_part_is_skipped(self):
        self._make(self.music / "song.mp3.part", age_seconds=60)

        self.assertEqual(find_stale_parts(self.music), [])

    def test_age_threshold_is_configurable(self):
        recent = self._make(self.music / "song.mp3.part", age_seconds=120)

        self.assertEqual(
            find_stale_parts(self.music, min_age_seconds=60), [recent]
        )
        self.assertEqual(find_stale_parts(self.music, min_age_seconds=3600), [])

    def test_every_supported_extension_is_matched(self):
        expected = [
            self._make(self.music / f"song{ext}.part")
            for ext in parts.AUDIO_EXTS
        ]

        self.assertEqual(find_stale_parts(self.music), sorted(expected))

    def test_non_part_and_plain_audio_are_not_matched(self):
        self._make(self.music / "song.mp3")
        self._make(self.music / "song.part")
        self._make(self.music / "song.txt.part")
        self._make(self.music / "notes.txt")

        self.assertEqual(find_stale_parts(self.music), [])

    def test_is_stale_part_helper(self):
        self.assertTrue(is_stale_part(Path("song.mp3.part")))
        self.assertTrue(is_stale_part(Path("song.MP3.part")))
        self.assertFalse(is_stale_part(Path("song.mp3")))
        self.assertFalse(is_stale_part(Path("song.part")))
        self.assertFalse(is_stale_part(Path("song.txt.part")))

    # ── deletion ──────────────────────────────────────────────────────
    def test_yes_deletes_old_part(self):
        old = self._make(self.music / "song.mp3.part")

        result, _ = self._clean(auto_yes=True)

        self.assertEqual(result, 1)
        self.assertFalse(old.exists())

    def test_declined_prompt_keeps_file(self):
        old = self._make(self.music / "song.mp3.part")

        result, confirm = self._clean(auto_yes=False, confirm_return=False)

        self.assertEqual(result, 0)
        self.assertTrue(old.exists())
        confirm.assert_called_once()

    def test_accepted_prompt_deletes_file(self):
        old = self._make(self.music / "song.mp3.part")

        result, _ = self._clean(auto_yes=False, confirm_return=True)

        self.assertEqual(result, 1)
        self.assertFalse(old.exists())

    def test_recent_part_is_kept_even_with_yes(self):
        recent = self._make(self.music / "song.mp3.part", age_seconds=60)

        result, confirm = self._clean(auto_yes=True)

        self.assertEqual(result, 0)
        self.assertTrue(recent.exists())
        confirm.assert_not_called()

    def test_plain_audio_and_non_part_untouched(self):
        plain = self._make(self.music / "song.mp3")
        text = self._make(self.music / "notes.txt")

        result, _ = self._clean(auto_yes=True)

        self.assertEqual(result, 0)
        self.assertTrue(plain.exists())
        self.assertTrue(text.exists())

    def test_nothing_outside_music_dir_is_deleted(self):
        outside = self._make(self.outside / "song.mp3.part")

        result, _ = self._clean(auto_yes=True)

        self.assertEqual(result, 0)
        self.assertTrue(outside.exists())

    def test_reports_count_and_total_size(self):
        self._make(self.music / "a.mp3.part", size=2048)
        self._make(self.music / "b.flac.part", size=2048)

        result, _ = self._clean(auto_yes=True)

        text = self.out.getvalue()
        self.assertEqual(result, 2)
        self.assertIn("2 stale .part file(s)", text)
        self.assertIn("Removed 2 stale .part file(s)", text)

    def test_no_stale_parts_reports_clean(self):
        result, confirm = self._clean(auto_yes=True)

        self.assertEqual(result, 0)
        self.assertIn("No stale .part files found", self.out.getvalue())
        confirm.assert_not_called()


class CleanPartsCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_options_are_passed_through(self):
        runner = CliRunner()
        with (
            mock.patch("musiq.cli._music_dir", return_value=self.tmp),
            mock.patch("musiq.parts.clean_parts") as clean,
        ):
            result = runner.invoke(
                cli, ["clean-parts", "--min-age-seconds", "120", "--yes"]
            )

        self.assertEqual(result.exit_code, 0, result.output)
        clean.assert_called_once_with(
            self.tmp, min_age_seconds=120, auto_yes=True
        )


if __name__ == "__main__":
    unittest.main()
