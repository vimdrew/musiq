"""Tests for duplicate grouping and deletion behaviour."""

import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

from musiq import duplicates
from musiq.duplicates import TrackFile, _delete_paths


class DedupeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.one = self.tmp / "Artist" / "One" / "song.mp3"
        self.two = self.tmp / "Artist" / "Two" / "song.mp3"
        for p in (self.one, self.two):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"audio")

    def _record(self, path, *, album="One", duration=200.0, isrc="", mbid=""):
        return TrackFile(
            path=path,
            mtime=1.0,
            title="Intro",
            artist="Artist",
            album=album,
            duration_sec=duration,
            isrc=isrc,
            mbid=mbid,
        )

    def _run(self, records, **kwargs):
        by_path = {r.path: r for r in records}

        def read(path):
            return by_path.get(path)

        out = io.StringIO()
        with (
            mock.patch.object(duplicates, "_read_track", side_effect=read),
            mock.patch.object(duplicates, "console", Console(file=out, width=120)),
            mock.patch.object(duplicates, "remove_download_by_path"),
        ):
            return duplicates.dedupe(self.tmp, **kwargs), out.getvalue()

    def test_same_title_on_different_albums_never_groups(self):
        result, _ = self._run([
            self._record(self.one, album="One"),
            self._record(self.two, album="Two"),
        ])

        self.assertEqual(result, 0)
        self.assertTrue(self.one.is_file())
        self.assertTrue(self.two.is_file())

    def test_same_album_within_two_seconds_groups(self):
        records = [
            self._record(self.one, duration=200.0),
            self._record(self.two, duration=201.5),
        ]
        with mock.patch.object(duplicates.click, "confirm", return_value=False) as confirm:
            result, _ = self._run(records, auto_yes=True)

        self.assertEqual(result, 0)
        confirm.assert_called_once_with("Delete 1 files?", default=False)
        self.assertTrue(self.one.is_file())
        self.assertTrue(self.two.is_file())

    def test_same_album_outside_two_seconds_does_not_group(self):
        records = [
            self._record(self.one, duration=200.0),
            self._record(self.two, duration=202.5),
        ]
        with mock.patch.object(duplicates.click, "confirm") as confirm:
            result, _ = self._run(records, auto_yes=True)

        self.assertEqual(result, 0)
        confirm.assert_not_called()

    def test_matching_isrc_overrides_duration_mismatch(self):
        records = [
            self._record(self.one, duration=100.0, isrc="US1234567890"),
            self._record(self.two, duration=250.0, isrc="US1234567890"),
        ]
        with mock.patch.object(duplicates.click, "confirm", return_value=False) as confirm:
            self._run(records, auto_yes=True)

        confirm.assert_called_once()

    def test_auto_yes_deletes_after_confirmation(self):
        records = [
            self._record(self.one, duration=200.0),
            self._record(self.two, duration=200.0),
        ]
        with mock.patch.object(duplicates.click, "confirm", return_value=True):
            result, _ = self._run(records, auto_yes=True)

        self.assertEqual(result, 1)
        self.assertEqual(sum(p.exists() for p in (self.one, self.two)), 1)

    def test_missing_file_counts_as_skipped(self):
        missing = self.tmp / "gone.mp3"

        deleted, skipped = _delete_paths([missing])

        self.assertEqual(deleted, [])
        self.assertEqual(skipped, [missing])


if __name__ == "__main__":
    unittest.main()
