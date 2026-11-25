"""FLAC output is tagged with Vorbis comments and picture blocks, not ID3."""

import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mutagen.flac import FLAC

from musiq import tagger
from musiq.tagger import read_id3_tags, rewrite_id3_tags, tag_file


def _make_flac(path: Path) -> None:
    """Minimal valid FLAC: magic plus a STREAMINFO metadata block."""
    sample_rate_bits = (44100 << 44) | ((2 - 1) << 41) | ((16 - 1) << 36)
    streaminfo = (
        struct.pack(">HH", 4096, 4096)
        + b"\x00" * 6
        + sample_rate_bits.to_bytes(8, "big")
        + b"\x00" * 16
    )
    path.write_bytes(b"fLaC" + bytes([0x80, 0, 0, len(streaminfo)]) + streaminfo)


class FlacTagWriterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_flac_tag_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.track = self.tmp / "Artist - Title.flac"
        _make_flac(self.track)

    def test_tag_file_writes_vorbis_comments(self):
        tag_file(
            self.track,
            title="Title",
            artist="A",
            album="Album",
            track_number=3,
            year="2024",
            genre="Hip-Hop/Rap",
            artists=["A", "B", "C"],
            album_artist="A",
        )

        raw = FLAC(str(self.track))
        self.assertEqual(raw["title"], ["Title"])
        self.assertEqual(raw["artist"], ["A", "B", "C"])
        self.assertEqual(raw["albumartist"], ["A"])
        self.assertEqual(raw["album"], ["Album"])
        self.assertEqual(raw["tracknumber"], ["3"])
        self.assertEqual(raw["date"], ["2024"])
        self.assertEqual(raw["genre"], ["Hip-Hop"])
        # The format-agnostic read path sees the same values.
        self.assertEqual(read_id3_tags(self.track)["artists"], ["A", "B", "C"])

    def test_rewrite_clears_previous_comments(self):
        tag_file(
            self.track, title="Old", artist="Old Artist", album="Old Album",
            track_number=1, year="", genre="",
        )
        raw = FLAC(str(self.track))
        raw["legacy"] = ["stale"]
        raw.save()

        rewrite_id3_tags(self.track, {
            "title": "New",
            "artists": ["A", "B"],
            "album_artist": "A",
            "album": "New Album",
            "track_num": 2,
            "genre": "Rock",
            "year": "2025",
        })

        raw = FLAC(str(self.track))
        self.assertEqual(raw["title"], ["New"])
        self.assertEqual(raw["artist"], ["A", "B"])
        self.assertEqual(raw["date"], ["2025"])
        self.assertNotIn("legacy", raw)

    def test_tag_file_writes_cover_picture(self):
        img = {
            "picture_type": 3,
            "image_data": b"\xff\xd8\xff\xd9",
            "mime_type": "image/jpeg",
            "description": "",
        }
        with mock.patch.object(tagger, "fetch_cover_image", return_value=img):
            tag_file(
                self.track, title="Title", artist="A", album="Album",
                track_number=1, year="", genre="", cover_url="http://example/art.jpg",
            )

        raw = FLAC(str(self.track))
        self.assertEqual(len(raw.pictures), 1)
        self.assertEqual(raw.pictures[0].data, img["image_data"])
        self.assertEqual(raw.pictures[0].mime, "image/jpeg")


if __name__ == "__main__":
    unittest.main()
