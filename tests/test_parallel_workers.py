"""Concurrency tests for the parallel download worker pool.

``_parallel_process`` runs ``process_track`` on several threads. The shared
resources it touches are already serialised at their point of use — history
writes by ``history._lock``, Deezer/MusicBrainz by their own gates — and the
only unguarded decision was which output filename each worker owns. These
tests pin both: every worker's history row lands and results keep track
order, and two workers downloading the same artist+title still write two
distinct, intact files.
"""

import contextlib
import itertools
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from musiq import downloader, history
from musiq.perf import PerfRecord


class ParallelProcessOrderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_parallel_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_dir = self.tmp / "db"
        self.db_dir.mkdir()
        for patcher in (
            mock.patch.object(history, "DB_DIR", self.db_dir),
            mock.patch.object(history, "DB_PATH", self.db_dir / "history.db"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_results_keep_track_order_and_every_history_row_lands(self):
        tracks = [
            {"id": f"id{i}", "title": f"T{i}", "artist": "A", "artists": ["A"]}
            for i in range(12)
        ]

        def fake_process(track, **_kwargs):
            # Concurrent history writes from every worker thread.
            history.add_download(
                track["id"], track["title"], "A", "Alb", f"/x/{track['id']}.flac"
            )
            history.insert_perf(
                PerfRecord(
                    spotify_id=track["id"], title=track["title"],
                    artist="A", status="ok",
                )
            )
            return {
                "status": "downloaded", "title": track["title"],
                "artist": "A", "duration": 0,
            }

        with (
            mock.patch.object(downloader, "process_track", side_effect=fake_process),
            mock.patch.object(
                downloader, "make_download_progress",
                return_value=contextlib.nullcontext(),
            ),
        ):
            results = downloader._parallel_process(
                tracks, no_itunes=True, no_deezer=True, dry_run=False,
                force=False, workers=6, verbose=False,
            )

        # Results come back in input track order, not completion order.
        self.assertEqual([r["title"] for r in results], [f"T{i}" for i in range(12)])

        rows = history.get_all_downloads()
        self.assertEqual(len(rows), 12)
        self.assertEqual({r[0] for r in rows}, {f"id{i}" for i in range(12)})
        self.assertEqual(history.get_stats()["ok"], 12)


class ParallelSameTitleReservationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_parallel_"))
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
        # Start with a clean reservation table.
        downloader._reserved_paths.clear()

    def _run_two_workers(self):
        barrier = threading.Barrier(2)
        video_ids = itertools.count()

        def fake_search(title, artist):
            return {"video_id": f"vid{next(video_ids)}"}

        def fake_download(dl_url, ydl_opts, title, artist, duration_sec, perf, progress):
            # Both workers finish their download before either picks a path,
            # so they race on the final-path decision.
            barrier.wait(timeout=5)
            vid = dl_url.rsplit("=", 1)[-1]
            p = Path(tempfile.mkdtemp(prefix="musiq_dl_")) / f"{vid}.flac"
            p.write_bytes(f"AUDIO-{vid}".encode())
            self.addCleanup(shutil.rmtree, p.parent, ignore_errors=True)
            return p, 1

        def track(tid):
            return {
                "id": tid, "title": "Song", "artist": "Artist",
                "artists": ["Artist"], "album": "Album", "duration_ms": 1000,
                "_source_type": "album",
                "_itunes_cache": {
                    "genre": "", "year": "", "artwork_url": "", "album": "Album",
                },
                "_deezer_cache": {"ok": False},
            }

        tracks = [track("id-a"), track("id-b")]

        with (
            mock.patch.object(downloader, "music_dir", return_value=self.music),
            mock.patch.object(downloader, "search_song", side_effect=fake_search),
            mock.patch.object(downloader, "_do_download", side_effect=fake_download),
            mock.patch.object(downloader, "tag_file"),
            mock.patch.object(
                downloader, "make_download_progress",
                return_value=contextlib.nullcontext(),
            ),
        ):
            return downloader._parallel_process(
                tracks, no_itunes=False, no_deezer=False, dry_run=False,
                force=False, workers=2, verbose=False,
            )

    def _assert_two_distinct_files(self, results):
        self.assertEqual([r["status"] for r in results], ["downloaded", "downloaded"])
        album = self.music / "Artist" / "Album"
        files = sorted(album.glob("Artist - Song*.flac"))
        self.assertEqual(len(files), 2)
        # Both files hold their own download intact — nothing was overwritten.
        self.assertEqual(
            sorted(f.read_bytes() for f in files),
            [b"AUDIO-vid0", b"AUDIO-vid1"],
        )

    def test_same_artist_title_workers_get_distinct_files(self):
        self._assert_two_distinct_files(self._run_two_workers())

    def test_same_artist_title_workers_survive_without_hardlinks(self):
        """Concurrent same-name placement must not depend on os.link."""
        with mock.patch.object(
            downloader.os, "link", side_effect=OSError("hardlinks not supported")
        ):
            results = self._run_two_workers()

        self._assert_two_distinct_files(results)


if __name__ == "__main__":
    unittest.main()
