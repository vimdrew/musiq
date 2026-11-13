"""Tests for duplicate grouping and deletion behaviour."""

import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mutagen import File as MutagenFile
from mutagen.id3 import ID3, TALB, TIT2, TPE1, TRCK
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


_FFMPEG = shutil.which("ffmpeg")


@unittest.skipUnless(_FFMPEG, "ffmpeg not available")
class DedupeFormatsTest(unittest.TestCase):
    """The scan must cover every supported format, not just MP3."""

    _CODECS = {
        ".mp3": ["-c:a", "libmp3lame", "-b:a", "128k"],
        ".flac": ["-c:a", "flac"],
        ".m4a": ["-c:a", "aac", "-b:a", "128k"],
        ".ogg": ["-c:a", "libvorbis", "-b:a", "128k"],
        ".opus": ["-c:a", "libopus", "-b:a", "96k"],
    }

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.out = io.StringIO()

    def _make_audio(self, rel: str, ext: str, *, title="Intro", artist="Artist",
                    album="One", track="1") -> Path:
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                _FFMPEG, "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                "-t", "1", *self._CODECS[ext], str(p),
            ],
            check=True,
        )
        if ext == ".mp3":
            audio = ID3(str(p))
            audio.add(TIT2(encoding=3, text=title))
            audio.add(TPE1(encoding=3, text=artist))
            audio.add(TALB(encoding=3, text=album))
            audio.add(TRCK(encoding=3, text=track))
            audio.save()
        else:
            audio = MutagenFile(str(p))
            audio["title"] = title
            audio["artist"] = artist
            audio["album"] = album
            audio["tracknumber"] = track
            audio.save()
        return p

    def _run(self, *, auto_yes=True, confirm_return=False):
        with (
            mock.patch.object(duplicates, "_official_duration_map", return_value={}),
            mock.patch.object(duplicates, "console", Console(file=self.out, width=120)),
            mock.patch.object(duplicates, "remove_download_by_path"),
            mock.patch.object(
                duplicates.click, "confirm", return_value=confirm_return
            ) as confirm,
        ):
            result = duplicates.dedupe(self.tmp, auto_yes=auto_yes)
        return result, confirm

    def test_flac_duplicates_are_grouped(self):
        self._make_audio("A/One/song.flac", ".flac")
        self._make_audio("A/Two/song.flac", ".flac")

        _, confirm = self._run()

        confirm.assert_called_once_with("Delete 1 files?", default=False)

    def test_opus_duplicates_are_grouped(self):
        self._make_audio("A/One/song.opus", ".opus")
        self._make_audio("A/Two/song.opus", ".opus")

        _, confirm = self._run()

        confirm.assert_called_once()

    def test_cross_format_duplicates_are_grouped(self):
        self._make_audio("A/One/song.mp3", ".mp3")
        self._make_audio("A/Two/song.flac", ".flac")

        _, confirm = self._run()

        confirm.assert_called_once()

    def test_only_non_audio_reports_none_found(self):
        (self.tmp / "notes.txt").write_text("hi")

        result, confirm = self._run()

        self.assertEqual(result, 0)
        self.assertIn("No audio files found", self.out.getvalue())
        confirm.assert_not_called()


if __name__ == "__main__":
    unittest.main()
