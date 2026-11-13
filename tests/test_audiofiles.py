"""Tests for the format-agnostic tag reader in ``musiq.audiofiles``."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3, TALB, TIT2, TPE1, TRCK, TXXX
from mutagen.mp4 import MP4

from musiq import audiofiles

_FFMPEG = shutil.which("ffmpeg")


@unittest.skipUnless(_FFMPEG, "ffmpeg not available")
class ReadAudioTagsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def _encode(self, name: str, codec: list[str]) -> Path:
        p = self.tmp / name
        subprocess.run(
            [
                _FFMPEG, "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                "-t", "1", *codec, str(p),
            ],
            check=True,
        )
        return p

    def _tag_mp3(self, p: Path) -> None:
        audio = ID3(str(p))
        audio.add(TIT2(encoding=3, text="My Song"))
        audio.add(TPE1(encoding=3, text=["Artist", "Guest"]))
        audio.add(TALB(encoding=3, text="My Album"))
        audio.add(TRCK(encoding=3, text="3/10"))
        audio.add(TXXX(encoding=3, desc="ISRC", text="US1234567890"))
        audio.save()

    def _tag_vorbis(self, p: Path) -> None:
        audio = MutagenFile(str(p))
        audio["title"] = "My Song"
        audio["artist"] = ["Artist", "Guest"]
        audio["album"] = "My Album"
        audio["tracknumber"] = "3/10"
        audio["isrc"] = "US1234567890"
        audio.save()

    def _tag_mp4(self, p: Path) -> None:
        audio = MP4(str(p))
        audio["\xa9nam"] = ["My Song"]
        audio["\xa9ART"] = ["Artist", "Guest"]
        audio["\xa9alb"] = ["My Album"]
        audio["trkn"] = [(3, 10)]
        audio["----:com.apple.iTunes:ISRC"] = [b"US1234567890"]
        audio.save()

    def _assert_common(self, tags: dict) -> None:
        self.assertEqual(tags["title"], "My Song")
        self.assertEqual(tags["artist"], "Artist, Guest")
        self.assertEqual(tags["album"], "My Album")
        self.assertEqual(tags["track_num"], 3)
        self.assertGreater(tags["duration_sec"], 0.0)
        self.assertFalse(tags["has_art"])

    def test_mp3(self):
        p = self._encode("a.mp3", ["-c:a", "libmp3lame", "-b:a", "128k"])
        self._tag_mp3(p)

        tags = audiofiles.read_audio_tags(p)

        self._assert_common(tags)
        self.assertEqual(tags["isrc"], "US1234567890")
        self.assertFalse(tags["lossless"])

    def test_flac(self):
        p = self._encode("a.flac", ["-c:a", "flac"])
        self._tag_vorbis(p)

        tags = audiofiles.read_audio_tags(p)

        self._assert_common(tags)
        self.assertEqual(tags["isrc"], "US1234567890")
        self.assertTrue(tags["lossless"])

    def test_ogg(self):
        p = self._encode("a.ogg", ["-c:a", "libvorbis", "-b:a", "128k"])
        self._tag_vorbis(p)

        tags = audiofiles.read_audio_tags(p)

        self._assert_common(tags)
        self.assertEqual(tags["isrc"], "US1234567890")
        self.assertFalse(tags["lossless"])

    def test_opus(self):
        p = self._encode("a.opus", ["-c:a", "libopus", "-b:a", "96k"])
        self._tag_vorbis(p)

        tags = audiofiles.read_audio_tags(p)

        self._assert_common(tags)
        self.assertEqual(tags["isrc"], "US1234567890")
        self.assertFalse(tags["lossless"])

    def test_m4a(self):
        p = self._encode("a.m4a", ["-c:a", "aac", "-b:a", "128k"])
        self._tag_mp4(p)

        tags = audiofiles.read_audio_tags(p)

        self._assert_common(tags)
        self.assertEqual(tags["isrc"], "US1234567890")
        self.assertFalse(tags["lossless"])

    def test_flac_cover_is_detected(self):
        p = self._encode("art.flac", ["-c:a", "flac"])
        audio = FLAC(str(p))
        audio["title"] = "My Song"
        audio["artist"] = "Artist"
        pic = Picture()
        pic.type = 3
        pic.mime = "image/jpeg"
        pic.data = b"\xff\xd8\xff\xe0jpeg"
        audio.add_picture(pic)
        audio.save()

        tags = audiofiles.read_audio_tags(p)

        self.assertTrue(tags["has_art"])

    def test_unsupported_file_returns_empty(self):
        p = self.tmp / "notes.txt"
        p.write_text("hello")

        self.assertEqual(audiofiles.read_audio_tags(p), {})

    def test_audio_exts_covers_every_supported_format(self):
        self.assertEqual(
            audiofiles.AUDIO_EXTS, {".mp3", ".m4a", ".flac", ".ogg", ".opus"}
        )


if __name__ == "__main__":
    unittest.main()
