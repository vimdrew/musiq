"""Tests for `musiq history --prune` and `history.prune_history`."""

import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from click.testing import CliRunner
from rich.console import Console

from musiq import cli, history
from musiq.history import prune_history


class PruneHistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_prune_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        self.music.mkdir()
        self.db_dir = self.tmp / "db"
        self.db_dir.mkdir()
        for patcher in (
            mock.patch.object(history, "DB_DIR", self.db_dir),
            mock.patch.object(history, "DB_PATH", self.db_dir / "history.db"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _touch(self, rel: str) -> Path:
        p = self.music / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"audio")
        return p

    def test_dry_run_reports_but_keeps_missing_row(self):
        missing = self.music / "Artist" / "Album" / "gone.mp3"
        history.add_download("id1", "Gone", "Artist", "Album", str(missing))

        result = prune_history(self.music, apply=False)

        self.assertEqual(result["repointed"], [])
        self.assertEqual(result["missing"], [("id1", str(missing))])
        self.assertEqual(history.get_file_path("id1"), str(missing))

    def test_apply_deletes_row_whose_file_is_gone(self):
        missing = self.music / "Artist" / "Album" / "gone.mp3"
        history.add_download("id1", "Gone", "Artist", "Album", str(missing))

        result = prune_history(self.music, apply=True)

        self.assertEqual(result["missing"], [("id1", str(missing))])
        self.assertIsNone(history.get_file_path("id1"))

    def test_apply_repoints_when_nn_prefix_stripped(self):
        # Stored path still carries the old "NN - " prefix; the file on disk
        # was renamed to the stripped form.
        actual = self._touch("Artist/Album/Artist - Song.mp3")
        stale = self.music / "Artist" / "Album" / "01 - Artist - Song.mp3"
        history.add_download("id1", "Song", "Artist", "Album", str(stale))

        result = prune_history(self.music, apply=True)

        self.assertEqual(result["repointed"], [("id1", str(stale), str(actual))])
        self.assertEqual(result["missing"], [])
        self.assertEqual(history.get_file_path("id1"), str(actual))

    def test_apply_repoints_to_same_filename_elsewhere(self):
        actual = self._touch("Artist/Other/Artist - Song.mp3")
        stale = self.music / "Artist" / "Album" / "Artist - Song.mp3"
        history.add_download("id1", "Song", "Artist", "Album", str(stale))

        result = prune_history(self.music, apply=True)

        self.assertEqual(result["repointed"], [("id1", str(stale), str(actual))])
        self.assertEqual(result["missing"], [])
        self.assertEqual(history.get_file_path("id1"), str(actual))

    def test_existing_rows_are_left_alone(self):
        present = self._touch("Artist/Album/Artist - Song.mp3")
        history.add_download("id1", "Song", "Artist", "Album", str(present))

        result = prune_history(self.music, apply=True)

        self.assertEqual(result["repointed"], [])
        self.assertEqual(result["missing"], [])
        self.assertEqual(history.get_file_path("id1"), str(present))


class HistoryPruneCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_prune_cli_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        self.music.mkdir()
        self.db_dir = self.tmp / "db"
        self.db_dir.mkdir()
        for patcher in (
            mock.patch.object(history, "DB_DIR", self.db_dir),
            mock.patch.object(history, "DB_PATH", self.db_dir / "history.db"),
            mock.patch.object(cli, "_music_dir", return_value=self.music),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.out = io.StringIO()
        self.patch_console = mock.patch.object(
            cli, "console", Console(file=self.out, width=200)
        )
        self.patch_console.start()
        self.addCleanup(self.patch_console.stop)

    def test_prune_is_dry_run_by_default(self):
        missing = self.music / "gone.mp3"
        history.add_download("id1", "Gone", "Artist", "Album", str(missing))

        result = CliRunner().invoke(cli.cli, ["history", "--prune"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Dry run", self.out.getvalue())
        self.assertEqual(history.get_file_path("id1"), str(missing))

    def test_prune_apply_deletes(self):
        missing = self.music / "gone.mp3"
        history.add_download("id1", "Gone", "Artist", "Album", str(missing))

        result = CliRunner().invoke(cli.cli, ["history", "--prune", "--apply"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Pruned", self.out.getvalue())
        self.assertIsNone(history.get_file_path("id1"))


if __name__ == "__main__":
    unittest.main()
