"""The shared library scan: one walk, classified by extension.

`duplicates.dedupe`, `folders.scan_library` and `parts.find_stale_parts`
all used to walk the tree once per supported extension. They now share
`audiofiles.scan_library`, which does a single walk. These tests pin the
result to what the old per-extension walks produced.
"""

import io
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

from musiq import audiofiles, duplicates, folders, parts


def _legacy_audio(root: Path) -> list[Path]:
    """The old duplicates/folders scan: one rglob per supported extension."""
    return sorted(
        p
        for ext in audiofiles.AUDIO_EXTS
        for p in root.rglob(f"*{ext}")
        if p.is_file()
    )


def _legacy_parts(root: Path) -> list[Path]:
    """The old parts scan: one rglob for *.part, filtered by extension."""
    return sorted(
        p for p in root.rglob("*.part") if p.is_file() and audiofiles.is_audio_part(p)
    )


class SharedScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = self.tmp / "Music"

        album = self.root / "Artist" / "Album"
        album.mkdir(parents=True)
        for name in ("a.mp3", "b.flac", "c.m4a", "d.ogg", "e.opus"):
            (album / name).write_bytes(b"audio")
        # Temp/other files that must not be classified as audio.
        (album / "a.mp3.part").write_bytes(b"partial")
        (album / "plain.part").write_bytes(b"partial")
        (album / "notes.txt.part").write_bytes(b"partial")
        (album / "notes.txt").write_text("hi")
        (self.root / "Artist" / "a.mp3").write_bytes(b"at artist root")

    def test_classifies_audio_and_parts(self):
        scan = audiofiles.scan_library(self.root)

        self.assertEqual(
            sorted(p.relative_to(self.root).as_posix() for p in scan.audio),
            [
                "Artist/Album/a.mp3",
                "Artist/Album/b.flac",
                "Artist/Album/c.m4a",
                "Artist/Album/d.ogg",
                "Artist/Album/e.opus",
                "Artist/a.mp3",
            ],
        )
        self.assertEqual(
            [p.relative_to(self.root).as_posix() for p in scan.parts],
            ["Artist/Album/a.mp3.part"],
        )

    def test_audio_matches_the_old_per_extension_walk(self):
        scan = audiofiles.scan_library(self.root)

        self.assertEqual(scan.audio, _legacy_audio(self.root))

    def test_tags_are_read_once_per_audio_file(self):
        seen: list[Path] = []

        def reader(path: Path):
            seen.append(path)
            return ("Album", "Title")

        scan = audiofiles.scan_library(self.root, read_tags=reader)

        self.assertEqual(sorted(seen), scan.audio)
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(scan.tags[scan.audio[0]], ("Album", "Title"))

    def test_missing_root_is_empty(self):
        scan = audiofiles.scan_library(self.tmp / "nope")

        self.assertEqual(scan.audio, [])
        self.assertEqual(scan.parts, [])


class CallersUseSharedScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = self.tmp / "Music"
        album = self.root / "Artist" / "Wrong"
        album.mkdir(parents=True)
        # Tagged MP3 (folder name deliberately disagrees with the album tag).
        self.mp3 = album / "01 - Song.mp3"
        self.mp3.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00" + b"\x00" * 1024)
        from mutagen.id3 import ID3, TALB, TIT2

        audio = ID3(str(self.mp3))
        audio.add(TALB(encoding=3, text="Right"))
        audio.add(TIT2(encoding=3, text="Song"))
        audio.save()
        # Untagged FLAC + M4A siblings and a stale part file.
        (album / "02 - Extra.flac").write_bytes(b"flac")
        (album / "03 - Extra.m4a").write_bytes(b"m4a")
        self.part = album / "04 - Song.mp3.part"
        self.part.write_bytes(b"partial")
        old = time.time() - 7200
        os.utime(self.part, (old, old))

    def test_duplicates_scans_every_format_once(self):
        seen: list[Path] = []

        def record(path):
            seen.append(path)
            return None

        out = io.StringIO()
        with (
            mock.patch.object(duplicates, "_read_track", side_effect=record),
            mock.patch.object(duplicates, "console", Console(file=out, width=120)),
        ):
            duplicates.dedupe(self.root)

        self.assertEqual(sorted(seen), _legacy_audio(self.root))

    def test_folders_scan_matches_expected_issue(self):
        issues = folders.scan_library(self.root)

        self.assertEqual(len(issues), 1)
        issue = issues[0]
        self.assertEqual(issue.category, "rename")
        self.assertEqual(issue.tag_album, "Right")
        self.assertEqual(issue.target_folder, "Right")
        self.assertEqual(
            sorted(p.name for p in issue.untagged),
            ["02 - Extra.flac", "03 - Extra.m4a"],
        )

    def test_find_stale_parts_matches_the_old_walk(self):
        found = parts.find_stale_parts(self.root)

        self.assertEqual(found, _legacy_parts(self.root))
        self.assertEqual(found, [self.part])


if __name__ == "__main__":
    unittest.main()
