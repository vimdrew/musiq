"""Tests for `cli._find_tracks` library search.

The search must find every supported audio format, not just MP3: the
library can hold FLAC/M4A/Ogg files and `view`/`fix`/`retag`/`edit` all
resolve their target through this function.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from musiq import cli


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


if __name__ == "__main__":
    unittest.main()
