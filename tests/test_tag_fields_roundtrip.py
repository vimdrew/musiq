"""Round-trip tests for every field musiq writes to an MP3's ID3 tag.

``tag_file`` (download/import) and ``rewrite_id3_tags`` (edit/retag) must
write the same logical fields, and ``read_id3_tags`` must read them all back:
title, artist, album, album artist, track, disc, year, genre, composer and
cover art — including the multi-value TPE1/TPE2/TCOM frames (one frame,
null-separated values, the on-disk layout the rest of the pipeline and
NaviBeat expect).

These pin the behaviour of ``tag_file`` and ``rewrite_id3_tags``; the raw
frame layout is inspected with mutagen, so the assertions do not depend on
which library produced the bytes.
"""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mutagen.id3 import ID3

from musiq import tagger
from musiq.tagger import read_id3_tags, rewrite_id3_tags, tag_file


def synth_mp3(path: Path, frames_n: int = 24) -> None:
    """Write a tiny valid MPEG1 Layer3 silent file."""
    header = 0xFFFB9000  # MPEG1 L3, 128kbps, 44100Hz, stereo
    frame = struct.pack(">I", header) + b"\x00" * (417 - 4)
    with open(path, "wb") as fh:
        for _ in range(frames_n):
            fh.write(frame)


def raw_values(path: Path, frame_id: str) -> list[str]:
    """The on-disk text values of a frame, as mutagen reads them."""
    try:
        tags = ID3(str(path))
    except Exception:
        return []
    frame = tags.get(frame_id)
    if frame is None:
        return []
    text = getattr(frame, "text", None)
    if text is None:
        return []
    return [str(t) for t in text]


def frame_count(path: Path, frame_id: str) -> int:
    try:
        return sum(1 for key in ID3(str(path)).keys() if key == frame_id)
    except Exception:
        return 0


class TagFieldsRoundTripTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="musiq_tags_"))
        self.addCleanup(__import__("shutil").rmtree, self.tmp, ignore_errors=True)
        self.mp3 = self.tmp / "track.mp3"
        synth_mp3(self.mp3)

    def test_tag_file_writes_every_field(self):
        tag_file(
            self.mp3,
            "Song",
            artist="Drake",
            album="Album",
            track_number=3,
            year="2016",
            genre="Hip-Hop/Rap",
            artists=["Drake", "Young Thug"],
            album_artist="Various Artists",
            composer="Producer One, Producer Two",
        )

        tags = read_id3_tags(self.mp3)

        self.assertEqual(tags["title"], "Song")
        self.assertEqual(tags["artist"], "Drake, Young Thug")
        self.assertEqual(tags["artists"], ["Drake", "Young Thug"])
        self.assertEqual(tags["album_artist"], "Various Artists")
        self.assertEqual(tags["album"], "Album")
        self.assertEqual(tags["track_num"], 3)
        self.assertEqual(tags["year"], "2016")
        self.assertEqual(tags["genre"], "Hip-Hop")
        self.assertEqual(tags["composer"], "Producer One, Producer Two")

    def test_tag_file_multi_value_frames_stay_one_null_separated_frame(self):
        tag_file(
            self.mp3,
            "Song",
            artist="Drake",
            album="Album",
            track_number=1,
            year="2016",
            genre="Hip-Hop",
            artists=["Drake", "Young Thug"],
            album_artist="Various, Artists",
            composer="Producer One, Producer Two",
        )

        self.assertEqual(frame_count(self.mp3, "TPE1"), 1)
        self.assertEqual(raw_values(self.mp3, "TPE1"), ["Drake", "Young Thug"])
        self.assertEqual(raw_values(self.mp3, "TPE2"), ["Various", "Artists"])
        self.assertEqual(raw_values(self.mp3, "TCOM"), ["Producer One", "Producer Two"])

    def test_rewrite_writes_every_field_including_disc_and_cover(self):
        rewrite_id3_tags(
            self.mp3,
            {
                "title": "Song",
                "artist": "Drake, Young Thug",
                "artists": ["Drake", "Young Thug"],
                "album_artist": "Various Artists",
                "album": "Album",
                "track_num": 3,
                "disc_num": 2,
                "year": "2016",
                "genre": "Hip-Hop",
                "composer": "Producer One, Producer Two",
                "images": [
                    {
                        "picture_type": 3,
                        "image_data": b"\xff\xd8\xff\xe0jpegdata",
                        "mime_type": "image/jpeg",
                        "description": "cover",
                    }
                ],
            },
        )

        tags = read_id3_tags(self.mp3)

        self.assertEqual(tags["title"], "Song")
        self.assertEqual(tags["artist"], "Drake, Young Thug")
        self.assertEqual(tags["artists"], ["Drake", "Young Thug"])
        self.assertEqual(tags["album_artist"], "Various Artists")
        self.assertEqual(tags["album"], "Album")
        self.assertEqual(tags["track_num"], 3)
        self.assertEqual(tags["disc_num"], 2)
        self.assertEqual(tags["year"], "2016")
        self.assertEqual(tags["genre"], "Hip-Hop")
        self.assertEqual(tags["composer"], "Producer One, Producer Two")
        self.assertEqual(len(tags["images"]), 1)
        image = tags["images"][0]
        self.assertEqual(image["picture_type"], 3)
        self.assertEqual(image["mime_type"], "image/jpeg")
        self.assertEqual(image["description"], "cover")
        self.assertEqual(image["image_data"], b"\xff\xd8\xff\xe0jpegdata")

    def test_rewrite_clears_prior_frames(self):
        from mutagen.id3 import TXXX

        audio = ID3()
        audio.add(TXXX(encoding=3, desc="leftover", text="junk"))
        audio.save(self.mp3)

        rewrite_id3_tags(self.mp3, {"title": "Song", "artist": "Drake"})

        self.assertEqual(raw_values(self.mp3, "TXXX:leftover"), [])

    def test_tag_file_writes_cover_art(self):
        cover = {
            "picture_type": 3,
            "image_data": b"\xff\xd8\xff\xe0cover",
            "mime_type": "image/jpeg",
            "description": "",
        }
        with mock.patch.object(tagger, "fetch_cover_image", return_value=cover):
            tag_file(
                self.mp3,
                "Song",
                artist="Drake",
                album="Album",
                track_number=1,
                year="2016",
                genre="Hip-Hop",
                cover_url="http://example.invalid/cover.jpg",
            )

        tags = read_id3_tags(self.mp3)
        self.assertEqual(len(tags["images"]), 1)
        self.assertEqual(tags["images"][0]["image_data"], b"\xff\xd8\xff\xe0cover")
        self.assertEqual(tags["images"][0]["picture_type"], 3)

    def test_read_of_untagged_file_is_empty(self):
        self.assertEqual(read_id3_tags(self.mp3), {})


if __name__ == "__main__":
    unittest.main()
