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

    def test_same_name_under_other_artist_is_not_a_candidate(self):
        # Same filename but a different artist folder: a different track, so
        # the row must not be repointed there. With no candidate under its
        # own artist folder the file is simply gone.
        self._touch("OtherArtist/Album/Artist - Song.mp3")
        stale = self.music / "Artist" / "Album" / "Artist - Song.mp3"
        history.add_download("id1", "Song", "Artist", "Album", str(stale))

        result = prune_history(self.music, apply=True)

        self.assertEqual(result["repointed"], [])
        self.assertEqual(result["ambiguous"], [])
        self.assertEqual(result["missing"], [("id1", str(stale))])
        self.assertIsNone(history.get_file_path("id1"))

    def test_ambiguous_same_name_candidates_are_left_untouched(self):
        # Two same-name files under the same artist folder: we cannot tell
        # which one the row is, so it is never repointed or deleted.
        a = self._touch("Artist/Album/Artist - Song.mp3")
        b = self._touch("Artist/Single/Artist - Song.mp3")
        stale = self.music / "Artist" / "Gone" / "Artist - Song.mp3"
        history.add_download("id1", "Song", "Artist", "Gone", str(stale))

        result = prune_history(self.music, apply=True)

        self.assertEqual(result["repointed"], [])
        self.assertEqual(result["missing"], [])
        self.assertEqual(len(result["ambiguous"]), 1)
        sid, fp, candidates = result["ambiguous"][0]
        self.assertEqual(sid, "id1")
        self.assertEqual(fp, str(stale))
        self.assertEqual(sorted(candidates), sorted([str(a), str(b)]))
        self.assertEqual(history.get_file_path("id1"), str(stale))

    def test_prefix_rule_wins_over_ambiguous_candidates(self):
        # The same-folder "NN - " strip is deterministic, so it still repoints
        # even when other same-name files exist elsewhere under the artist.
        actual = self._touch("Artist/Album/Artist - Song.mp3")
        self._touch("Artist/Single/Artist - Song.mp3")
        stale = self.music / "Artist" / "Album" / "01 - Artist - Song.mp3"
        history.add_download("id1", "Song", "Artist", "Album", str(stale))

        result = prune_history(self.music, apply=True)

        self.assertEqual(result["repointed"], [("id1", str(stale), str(actual))])
        self.assertEqual(result["ambiguous"], [])
        self.assertEqual(result["missing"], [])
        self.assertEqual(history.get_file_path("id1"), str(actual))

    def test_apply_deletes_rows_with_null_or_empty_path(self):
        # A row with a NULL/empty file_path can never be matched by a
        # path-based delete, so --apply must remove it by rowid instead.
        history.add_download("id-null", "Gone", "Artist", "Album", None)
        history.add_download("id-empty", "Gone", "Artist", "Album", "")

        result = prune_history(self.music, apply=True)

        self.assertEqual(
            sorted(result["missing"]),
            sorted([("id-null", ""), ("id-empty", "")]),
        )
        self.assertIsNone(history.get_file_path("id-null"))
        self.assertIsNone(history.get_file_path("id-empty"))

    def test_dry_run_keeps_row_with_no_recorded_path(self):
        history.add_download("id-null", "Gone", "Artist", "Album", None)

        result = prune_history(self.music, apply=False)

        self.assertEqual(result["missing"], [("id-null", "")])
        self.assertIsNotNone(history.get_download("id-null"))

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

    def test_prune_apply_deletes_row_with_no_recorded_path(self):
        history.add_download("id-null", "Gone", "Artist", "Album", None)

        result = CliRunner().invoke(cli.cli, ["history", "--prune", "--apply"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("(no path recorded)", self.out.getvalue())
        self.assertIsNone(history.get_file_path("id-null"))

    def test_prune_apply_reports_ambiguous_and_keeps_row(self):
        (self.music / "Artist" / "Album").mkdir(parents=True)
        (self.music / "Artist" / "Single").mkdir(parents=True)
        (self.music / "Artist" / "Album" / "Artist - Song.mp3").write_bytes(b"a")
        (self.music / "Artist" / "Single" / "Artist - Song.mp3").write_bytes(b"b")
        stale = self.music / "Artist" / "Gone" / "Artist - Song.mp3"
        history.add_download("id1", "Song", "Artist", "Gone", str(stale))

        result = CliRunner().invoke(cli.cli, ["history", "--prune", "--apply"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Ambiguous", self.out.getvalue())
        self.assertEqual(history.get_file_path("id1"), str(stale))


if __name__ == "__main__":
    unittest.main()
