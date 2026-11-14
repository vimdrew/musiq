"""Behaviour tests for the interactive tag-writing commands.

``musiq edit`` and ``musiq retag-playlist`` rewrite a file's ID3 tags through
the real mutagen writer (nothing about the writer is mocked on the success
path). These pin three things the audit found untested: the tags actually
land on disk, a writer failure leaves the original file untouched, and a
tag-only rewrite never moves the file so its history row is unchanged.
"""

import contextlib
import io
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mutagen.id3 import ID3, TALB, TIT2, TPE1, TRCK
from rich.console import Console

from musiq import cli, history, spotify
from musiq.tagger import read_id3_tags


def make_tagged_mp3(path: Path, *, title="Old Title", artist="Old Artist",
                    album="Old Album", track=3) -> None:
    """Write a tiny valid MP3 with a known ID3 tag set."""
    header = 0xFFFB9000  # MPEG1 L3, 128kbps, 44100Hz, stereo
    frame = struct.pack(">I", header) + b"\x00" * (417 - 4)
    with open(path, "wb") as fh:
        for _ in range(24):
            fh.write(frame)
    audio = ID3()
    audio.add(TIT2(encoding=3, text=title))
    audio.add(TPE1(encoding=3, text=artist))
    audio.add(TALB(encoding=3, text=album))
    audio.add(TRCK(encoding=3, text=str(track)))
    audio.save(path)


class _HistoryIsolated(unittest.TestCase):
    def _isolate_history(self, tmp: Path) -> None:
        db_dir = tmp / "db"
        db_dir.mkdir()
        for patcher in (
            mock.patch.object(history, "DB_DIR", db_dir),
            mock.patch.object(history, "DB_PATH", db_dir / "history.db"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)


class EditCommandTest(_HistoryIsolated):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_edit_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        self.track = self.music / "Artist" / "Album" / "Artist - Song.mp3"
        self.track.parent.mkdir(parents=True)
        make_tagged_mp3(self.track, title="Old Title", artist="Old Artist",
                        album="Old Album", track=3)
        self._isolate_history(self.tmp)
        self.out = io.StringIO()

    _PROMPTS = ["New Title", "New Artist", "New Album", 7, 1, "Rock", "2024"]

    def _run(self, *, rewrite_error=None):
        patches = [
            mock.patch.object(cli, "console", Console(file=self.out, width=120)),
            mock.patch.object(cli, "_music_dir", return_value=self.music),
            mock.patch.object(cli, "_select_track", return_value=self.track),
            mock.patch.object(
                cli, "_track_parts", return_value=("Artist", "Album", "Song")
            ),
            mock.patch.object(cli.click, "confirm", return_value=True),
            mock.patch.object(cli, "_prompt", side_effect=list(self._PROMPTS)),
        ]
        if rewrite_error is not None:
            patches.append(
                mock.patch.object(cli, "rewrite_id3_tags", side_effect=rewrite_error)
            )
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            cli.edit.callback(("song",))

    def test_edit_writes_tags_through_mutagen(self):
        self._run()

        tags = read_id3_tags(self.track)
        self.assertEqual(tags["title"], "New Title")
        self.assertEqual(tags["artist"], "New Artist")
        self.assertEqual(tags["album"], "New Album")
        self.assertEqual(tags["track_num"], 7)
        self.assertEqual(tags["disc_num"], 1)
        self.assertEqual(tags["genre"], "Rock")
        self.assertEqual(tags["year"], "2024")

    def test_edit_leaves_original_file_untouched_on_failure(self):
        before = self.track.read_bytes()

        with self.assertRaises(RuntimeError):
            self._run(rewrite_error=RuntimeError("tagging failed"))

        self.assertEqual(self.track.read_bytes(), before)

    def test_edit_leaves_history_row_unchanged(self):
        # The file never moves, so its history row must keep pointing at it.
        history.add_download("id1", "Song", "Artist", "Album", str(self.track))

        self._run()

        self.assertEqual(history.get_file_path("id1"), str(self.track))
        self.assertEqual(history.get_download("id1")["file_path"], str(self.track))


class RetagPlaylistCommandTest(_HistoryIsolated):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_retag_playlist_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.track = self.tmp / "Artist" / "Album" / "Artist - Song.mp3"
        self.track.parent.mkdir(parents=True)
        make_tagged_mp3(self.track, title="Old Title", artist="Old Artist",
                        album="Old Album", track=3)
        self._isolate_history(self.tmp)
        self.out = io.StringIO()

    def _track(self) -> dict:
        return {
            "id": "sp1",
            "title": "New Title",
            "artist": "New Artist",
            "artists": ["New Artist"],
            "album": "New Album",
            "album_artist": "New Artist",
            "year": "2024",
            "cover_url": "",
        }

    def _run(self, *, real_history=False, rewrite_error=None):
        patches = [
            mock.patch.object(cli, "console", Console(file=self.out, width=120)),
            mock.patch.object(
                spotify, "extract_id_and_type", return_value=("playlist", "pl1")
            ),
            mock.patch.object(
                cli, "resolve_playlist_tracks",
                return_value=("My Playlist", [self._track()]),
            ),
            mock.patch.object(cli, "fetch_cover_image", return_value=None),
        ]
        if not real_history:
            patches.append(
                mock.patch.object(cli, "get_file_path", return_value=str(self.track))
            )
        if rewrite_error is not None:
            patches.append(
                mock.patch.object(cli, "rewrite_id3_tags", side_effect=rewrite_error)
            )
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            cli.retag_playlist.callback("https://open.spotify.com/playlist/pl1")

    def test_retag_playlist_writes_tags_through_mutagen(self):
        self._run()

        tags = read_id3_tags(self.track)
        # Title is not part of the playlist correction, so it is preserved.
        self.assertEqual(tags["title"], "Old Title")
        self.assertEqual(tags["artist"], "New Artist")
        self.assertEqual(tags["album"], "New Album")
        self.assertEqual(tags["year"], "2024")

    def test_retag_playlist_leaves_file_untouched_on_failure(self):
        before = self.track.read_bytes()

        self._run(rewrite_error=RuntimeError("tagging failed"))

        self.assertEqual(self.track.read_bytes(), before)
        self.assertIn("Failed to retag", self.out.getvalue())

    def test_retag_playlist_leaves_history_row_unchanged(self):
        history.add_download("sp1", "Old Title", "Old Artist", "Old Album",
                             str(self.track))

        self._run(real_history=True)

        self.assertEqual(history.get_file_path("sp1"), str(self.track))
        self.assertEqual(history.get_download("sp1")["file_path"], str(self.track))


if __name__ == "__main__":
    unittest.main()
