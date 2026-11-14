"""Tests for the minimal `musiq download` output.

Covers the yt-dlp progress wiring, the bordered bar, the persistent
result line, the single success line, the ``--verbose`` gating of
diagnostics, and the summary table.
"""

import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

from musiq import cli, deezer, display, downloader


class FakeProgress:
    """Stand-in for a rich ``Progress`` that records hook updates."""

    def __init__(self):
        self.updates = []
        self.removed = []

    def add_task(self, *args, **kwargs):
        return "task"

    def update(self, task, **kwargs):
        self.updates.append((task, kwargs))

    def remove_task(self, task):
        self.removed.append(task)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class BuildOptsTest(unittest.TestCase):
    def test_quiet_and_noprogress_are_set(self):
        opts = downloader._build_ydl_opts(Path("/tmp/musiq-test"))

        self.assertTrue(opts["quiet"])
        self.assertTrue(opts["no_warnings"])
        self.assertTrue(opts["noprogress"])


class ProgressHookTest(unittest.TestCase):
    def test_downloading_updates_completed_and_total(self):
        progress = FakeProgress()
        state = {}
        hook = downloader._download_progress_hook(progress, "task", state)

        hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
        self.assertEqual(progress.updates[-1], ("task", {"completed": 50, "total": 100}))
        self.assertEqual(state, {"completed": 50, "total": 100})

    def test_estimate_used_when_total_unknown(self):
        progress = FakeProgress()
        state = {}
        hook = downloader._download_progress_hook(progress, "task", state)

        hook(
            {
                "status": "downloading",
                "downloaded_bytes": 75,
                "total_bytes_estimate": 200,
            }
        )
        self.assertEqual(progress.updates[-1], ("task", {"completed": 75, "total": 200}))
        self.assertEqual(state, {"completed": 75, "total": 200})

    def test_finished_completes_the_bar(self):
        progress = FakeProgress()
        state = {}
        hook = downloader._download_progress_hook(progress, "task", state)

        hook({"status": "finished", "total_bytes": 100})
        self.assertEqual(progress.updates[-1], ("task", {"total": 100, "completed": 100}))
        self.assertEqual(state, {"completed": 100, "total": 100})


class BorderedBarTest(unittest.TestCase):
    def _render(self, text):
        out = io.StringIO()
        Console(file=out, width=200).print(text)
        return out.getvalue()

    def test_bar_has_bracket_borders(self):
        line = self._render(display.download_result_line("Artist — Song", size=100, total=100))

        self.assertIn("[", line)
        self.assertIn("]", line)
        self.assertIn(display._BAR_FILLED, line)
        self.assertNotIn(display._BAR_EMPTY, line)

    def test_empty_bar_has_no_fill(self):
        line = self._render(
            display.download_result_line("Artist — Song", size=0, total=100, failed=True)
        )

        self.assertIn(display._BAR_EMPTY, line)
        self.assertNotIn(display._BAR_FILLED, line)

    def test_partial_bar_has_both_fill_and_track(self):
        line = self._render(
            display.download_result_line("Artist — Song", size=50, total=100)
        )

        self.assertIn(display._BAR_FILLED, line)
        self.assertIn(display._BAR_EMPTY, line)

    def test_result_line_includes_size_and_speed(self):
        line = self._render(
            display.download_result_line(
                "Artist — Song", size=3_400_000, total=3_400_000, speed_bps=1_000_000
            )
        )

        self.assertIn("3.4 MB", line)
        self.assertIn("/s", line)


class DoDownloadFailureTest(unittest.TestCase):
    def test_failure_shows_bar_line_then_short_reason(self):
        out = io.StringIO()
        progress = FakeProgress()
        with (
            mock.patch.object(downloader, "make_download_progress", return_value=progress),
            mock.patch.object(
                downloader,
                "_ytm_download",
                side_effect=RuntimeError("network unreachable\nsecond line\nthird"),
            ),
            mock.patch.object(downloader, "console", Console(file=out, width=200)),
        ):
            result = downloader._do_download(
                "url", {}, "Song", "Artist", 60, downloader.PerfRecord()
            )

        self.assertIsNone(result)
        lines = [ln for ln in out.getvalue().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2)
        self.assertIn("Artist — Song [", lines[0])
        self.assertIn("✖ Artist — Song: network unreachable second line third", lines[1])
        self.assertEqual(progress.removed, ["task"])


class DoDownloadSuccessTest(unittest.TestCase):
    def test_success_shows_bar_line_with_size_and_speed(self):
        out = io.StringIO()
        progress = FakeProgress()
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        downloaded = tmp / "download.mp3"
        downloaded.write_bytes(b"x" * 1024)
        with (
            mock.patch.object(downloader, "make_download_progress", return_value=progress),
            mock.patch.object(downloader, "_ytm_download", return_value=downloaded),
            mock.patch.object(downloader, "console", Console(file=out, width=200)),
        ):
            result = downloader._do_download(
                "url", {}, "Song", "Artist", 60, downloader.PerfRecord()
            )

        self.assertIsNotNone(result)
        lines = [ln for ln in out.getvalue().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1)
        self.assertIn("Artist — Song [", lines[0])
        self.assertIn(display._BAR_FILLED, lines[0])
        self.assertEqual(progress.removed, ["task"])


class SuccessLineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        (self.music / "Artist" / "Album").mkdir(parents=True)
        self.temp_dir = self.tmp / "temp"
        self.temp_dir.mkdir()
        self.downloaded = self.temp_dir / "download.mp3"
        self.downloaded.write_bytes(b"audio")

    def _process(self, out):
        meta = {
            "id": "v1",
            "title": "Song",
            "artist": "Artist",
            "artists": ["Artist"],
            "album": "Album",
            "duration_ms": 187_000,
        }
        with (
            mock.patch.object(downloader, "music_dir", return_value=self.music),
            mock.patch.object(downloader, "search_song", return_value={"video_id": "yt"}),
            mock.patch.object(
                downloader.tempfile, "mkdtemp", return_value=str(self.temp_dir)
            ),
            mock.patch.object(downloader, "_do_download", return_value=(self.downloaded, 13)),
            mock.patch.object(downloader, "tag_file"),
            mock.patch.object(downloader, "add_download"),
            mock.patch.object(downloader, "insert_perf"),
            mock.patch.object(downloader, "track_exists", return_value=False),
            mock.patch.object(downloader, "console", Console(file=out, width=120)),
        ):
            return downloader.process_track(meta, no_itunes=True, no_deezer=True)

    def test_success_prints_single_artist_title_line(self):
        out = io.StringIO()
        result = self._process(out)

        self.assertEqual(result["status"], "downloaded")
        self.assertIn("✓ Artist — Song (3:07)", out.getvalue())
        self.assertNotIn("Downloaded:", out.getvalue())


class VerboseGatingTest(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        self.addCleanup(display.set_verbose, False)
        patcher = mock.patch.object(
            display, "console", Console(file=self.out, width=160)
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_vprint_is_silent_by_default(self):
        display.set_verbose(False)

        display.vprint("hello")

        self.assertEqual(self.out.getvalue(), "")

    def test_vprint_speaks_when_verbose(self):
        display.set_verbose(True)

        display.vprint("hello")

        self.assertIn("hello", self.out.getvalue())

    def test_mb_no_isrc_note_gated(self):
        downloader._mb_no_isrc_warned = False
        display.set_verbose(False)
        downloader._warn_mb_no_isrc()
        self.assertEqual(self.out.getvalue(), "")

        downloader._mb_no_isrc_warned = False
        display.set_verbose(True)
        downloader._warn_mb_no_isrc()
        self.assertIn("MusicBrainz confirmation skipped", self.out.getvalue())

    def test_deezer_search_failure_gated(self):
        display.set_verbose(False)
        with mock.patch.object(deezer, "_get", side_effect=RuntimeError("boom")):
            self.assertEqual(deezer._search_tracks("Artist", "Song"), [])
        self.assertEqual(self.out.getvalue(), "")

        display.set_verbose(True)
        with mock.patch.object(deezer, "_get", side_effect=RuntimeError("boom")):
            deezer._search_tracks("Artist", "Song")
        self.assertIn("Search failed: boom", self.out.getvalue())


class SummaryTableMarkupTest(unittest.TestCase):
    """Titles/artists with Rich markup must render literally, not crash."""

    def test_bracketed_title_and_artist_render_without_markup_error(self):
        out = io.StringIO()
        table = display.summary_table(
            [
                {
                    "status": "downloaded",
                    "title": "Song [/bad]",
                    "artist": "A [b] C",
                    "duration": 60,
                },
            ]
        )

        Console(file=out, width=120).print(table)

        text = out.getvalue()
        self.assertIn("Song [/bad]", text)
        self.assertIn("A [b] C", text)


class SummaryTableWrapTest(unittest.TestCase):
    """Long titles/artists truncate instead of wrapping to extra lines."""

    def test_long_title_and_many_artists_stay_on_one_line_per_row(self):
        title = "x" * 60
        artist = "Artist One, Artist Two, Artist Three, Artist Four"
        table = display.summary_table(
            [
                {"status": "downloaded", "title": title, "artist": artist, "duration": 60},
                {"status": "failed", "title": title, "artist": artist, "duration": 60},
            ]
        )

        out = io.StringIO()
        Console(file=out, width=80).print(table)

        text = out.getvalue()
        lines = text.splitlines()
        # Each row occupies exactly one line: a wrapping column would repeat
        # the title/artist across extra lines.
        self.assertEqual(sum("x" in ln for ln in lines), 2)
        self.assertEqual(sum("Artist One" in ln for ln in lines), 2)
        self.assertIn("\u2026", text)


class DownloadCommandSummaryTest(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        patcher = mock.patch.object(cli, "console", Console(file=self.out, width=160))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _run(self, results):
        with mock.patch.object(cli, "handle_url", return_value=results):
            cli.download.callback(
                "url",
                no_itunes=False,
                no_deezer=False,
                dry_run=False,
                force=False,
                workers=3,
                verbose=False,
            )

    def test_single_track_shows_the_summary(self):
        self._run([{"status": "downloaded", "title": "Song", "artist": "Artist", "duration": 60}])

        text = self.out.getvalue()
        self.assertIn("Download Summary", text)
        self.assertIn("Summary:", text)

    def test_multiple_tracks_show_the_summary_table(self):
        self._run(
            [
                {"status": "downloaded", "title": "A", "artist": "Artist", "duration": 60},
                {"status": "failed", "title": "B", "artist": "Artist", "duration": 60},
            ]
        )

        text = self.out.getvalue()
        self.assertIn("Download Summary", text)
        self.assertIn("Summary:", text)

    def test_verbose_flag_is_registered(self):
        self.assertIn("verbose", {p.name for p in cli.download.params})


if __name__ == "__main__":
    unittest.main()
