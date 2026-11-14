"""Tests for `cli._find_tracks` library search.

The search must find every supported audio format, not just MP3: the
library can hold FLAC/M4A/Ogg files and `view`/`fix`/`retag`/`edit` all
resolve their target through this function.
"""

import io
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mutagen.id3 import ID3, TIT2
from rich.console import Console

from musiq import cli


def _write_tagged_mp3(path: Path, title: str) -> None:
    """Write a tiny valid MP3 carrying just a TIT2 title frame."""
    header = 0xFFFB9000  # MPEG1 L3, 128kbps, 44100Hz, stereo
    frame = struct.pack(">I", header) + b"\x00" * (417 - 4)
    with open(path, "wb") as fh:
        for _ in range(24):
            fh.write(frame)
    audio = ID3()
    audio.add(TIT2(encoding=3, text=title))
    audio.save(path)


class FindTracksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_find_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        self.music.mkdir()

    def _touch(self, rel: str) -> Path:
        p = self.music / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"audio")
        return p

    def test_flac_is_found_by_search(self):
        flac = self._touch("Artist/Album/Artist - Song.flac")
        self._touch("Artist/Album/Artist - Other.mp3")

        hits = cli._find_tracks(self.music, "song")

        self.assertEqual(hits, [flac])

    def test_flac_is_found_when_only_format_present(self):
        flac = self._touch("Artist/Album/01 - Artist - Song.flac")
        hits = cli._find_tracks(self.music, "song")
        self.assertEqual(hits, [flac])

    def test_all_supported_formats_are_searched(self):
        created = {
            ext: self._touch(f"Artist/Album/Artist - Song{ext}")
            for ext in sorted(cli.AUDIO_EXTS)
        }
        hits = cli._find_tracks(self.music, "song")
        self.assertEqual(set(hits), set(created.values()))

    def test_non_audio_files_are_ignored(self):
        self._touch("Artist/Album/Artist - Song.flac")
        self._touch("Artist/Album/cover.jpg")
        self._touch("Artist/Album/notes.txt")

        hits = cli._find_tracks(self.music, "song")
        self.assertEqual([p.suffix for p in hits], [".flac"])

    def test_select_track_resolves_a_flac(self):
        flac = self._touch("Artist/Album/01 - Artist - Song.flac")
        self.assertEqual(cli._select_track(self.music, "song"), flac)


class SelectTrackSongColumnTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_songcol_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.music = self.tmp / "Music"
        self.music.mkdir()

    def _tagged(self, rel: str, title: str) -> Path:
        p = self.music / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        _write_tagged_mp3(p, title)
        return p

    def _untagged(self, rel: str) -> Path:
        p = self.music / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"audio")
        return p

    def test_song_column_prefers_title_tag_and_falls_back_to_stem(self):
        self._tagged("Artist/Album/01 - Artist - FileName.mp3", "Real Title")
        self._untagged("Artist/Album/02 - Artist - Other.mp3")

        out = io.StringIO()
        with (
            mock.patch.object(cli, "console", Console(file=out, width=120)),
            mock.patch.object(cli.click, "prompt", return_value=1),
        ):
            cli._select_track(self.music, "artist")

        text = out.getvalue()
        # Tagged file shows its title tag, not the filename.
        self.assertIn("Real Title", text)
        self.assertNotIn("FileName", text)
        # Untagged file falls back to the cleaned-up stem.
        self.assertIn("Artist - Other", text)


if __name__ == "__main__":
    unittest.main()
