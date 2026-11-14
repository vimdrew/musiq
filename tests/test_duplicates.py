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

from musiq import duplicates, history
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

    def _record(self, path, *, album="One", duration=200.0, isrc="", mbid="",
                track_num=0, has_art=False, bitrate_kbps=0.0, size_bytes=0,
                lossless=False, mtime=1.0):
        return TrackFile(
            path=path,
            mtime=mtime,
            title="Intro",
            artist="Artist",
            album=album,
            duration_sec=duration,
            isrc=isrc,
            mbid=mbid,
            track_num=track_num,
            has_art=has_art,
            bitrate_kbps=bitrate_kbps,
            size_bytes=size_bytes,
            lossless=lossless,
        )

    def _run(self, records, **kwargs):
        by_path = {r.path: r for r in records}

        def read(path):
            return by_path.get(path)

        out = io.StringIO()
        with (
            mock.patch.object(duplicates, "_read_track", side_effect=read),
            mock.patch.object(duplicates, "_official_duration_map", return_value={}),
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

    def test_lossless_copy_is_kept_over_lossy(self):
        """A FLAC outranks a 320k MP3 at matching duration."""
        records = [
            self._record(self.one, bitrate_kbps=320, size_bytes=8_000_000),
            self._record(self.two, bitrate_kbps=797, size_bytes=30_000_000,
                         lossless=True),
        ]
        with mock.patch.object(duplicates.click, "confirm", return_value=True):
            result, out = self._run(records, auto_yes=True)

        self.assertEqual(result, 1)
        self.assertTrue(self.two.is_file())   # FLAC kept
        self.assertFalse(self.one.is_file())  # MP3 deleted
        self.assertIn("KEEP (lossless)", out)

    def test_tie_is_broken_deterministically(self):
        """Identical scores fall back to a fixed order, not input order."""
        for records in (
            [self._record(self.one), self._record(self.two)],
            [self._record(self.two), self._record(self.one)],
        ):
            self.one.write_bytes(b"audio")
            self.two.write_bytes(b"audio")
            with mock.patch.object(duplicates.click, "confirm", return_value=True):
                result, out = self._run(records, auto_yes=True)

            self.assertEqual(result, 1)
            self.assertTrue(self.one.is_file())
            self.assertFalse(self.two.is_file())
            self.assertIn("KEEP (first by path)", out)

    def test_keep_reason_names_the_deciding_factor(self):
        """The KEEP row explains which factor won."""
        records = [
            self._record(self.one, bitrate_kbps=128, size_bytes=4_000_000),
            self._record(self.two, bitrate_kbps=320, size_bytes=8_000_000),
        ]
        with mock.patch.object(duplicates.click, "confirm", return_value=False):
            _, out = self._run(records, auto_yes=True)

        self.assertIn("KEEP (higher bitrate)", out)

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


class ScoreFileTest(unittest.TestCase):
    """Lossless must outrank lossy; ties break deterministically."""

    def _rec(self, name, *, bitrate=0.0, size=0, lossless=False, mtime=1.0):
        return TrackFile(
            path=Path(name), mtime=mtime, title="Intro", artist="Artist",
            album="One", duration_sec=200.0, bitrate_kbps=bitrate,
            size_bytes=size, lossless=lossless,
        )

    def test_lossless_outranks_lossy_at_matching_duration(self):
        mp3 = self._rec("/x/song.mp3", bitrate=320, size=8_000_000)
        flac = self._rec("/x/song.flac", bitrate=797, size=30_000_000, lossless=True)

        self.assertGreater(
            duplicates._score_file(flac, 200_000),
            duplicates._score_file(mp3, 200_000),
        )

    def test_keep_reason_is_lossless_when_format_decides(self):
        mp3 = self._rec("/x/song.mp3", bitrate=320, size=8_000_000)
        flac = self._rec("/x/song.flac", bitrate=797, size=30_000_000, lossless=True)
        for rec in (mp3, flac):
            rec.score = duplicates._score_file(rec, 200_000)

        self.assertEqual(duplicates._keep_reason(flac, mp3, {}), "lossless")

    def test_rank_key_is_independent_of_input_order(self):
        a = self._rec("/x/a.mp3")
        b = self._rec("/x/b.mp3")

        self.assertLess(duplicates._rank_key(a), duplicates._rank_key(b))
        self.assertEqual(
            sorted([b, a], key=duplicates._rank_key),
            sorted([a, b], key=duplicates._rank_key),
        )


class PrintGroupMarkupTest(unittest.TestCase):
    """Duplicate titles/artists with Rich markup render literally."""

    def test_bracketed_values_render_without_markup_error(self):
        group = [
            TrackFile(
                path=Path("/music/Artist/One/Song [/bad].mp3"),
                mtime=1.0,
                title="Song [/bad]",
                artist="A [b] C",
                album="Alb [x]",
                duration_sec=200.0,
                score=1.0,
                keep_reason="lossless",
            ),
            TrackFile(
                path=Path("/music/Artist/Two/Song [/bad].mp3"),
                mtime=1.0,
                title="Song [/bad]",
                artist="A [b] C",
                album="Alb [x]",
                duration_sec=200.0,
                score=0.5,
            ),
        ]
        out = io.StringIO()

        with mock.patch.object(duplicates, "console", Console(file=out, width=160)):
            duplicates._print_group(group, Path("/music"))

        text = out.getvalue()
        self.assertIn("Song [/bad]", text)
        self.assertIn("A [b] C", text)
        self.assertIn("Alb [x]", text)


class DeletePathsHistoryTest(unittest.TestCase):
    """Deleting a duplicate must not leave a history row pointing at it."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_dir = self.tmp / "db"
        self.db_dir.mkdir()
        for patcher in (
            mock.patch.object(history, "DB_DIR", self.db_dir),
            mock.patch.object(history, "DB_PATH", self.db_dir / "history.db"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_deleting_a_file_removes_its_history_row(self):
        path = self.tmp / "Artist" / "Album" / "song.mp3"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"audio")
        history.add_download("id1", "Song", "Artist", "Album", str(path))
        self.assertEqual(history.get_file_path("id1"), str(path))

        deleted, skipped = _delete_paths([path])

        self.assertEqual(deleted, [path])
        self.assertEqual(skipped, [])
        self.assertFalse(path.exists())
        self.assertIsNone(history.get_file_path("id1"))


if __name__ == "__main__":
    unittest.main()
