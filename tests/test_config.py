"""Tests for the shared credentials config file (~/.musiq/config)."""

import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from musiq import config


class UserConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.cfg = self.tmp / ".musiq" / "config"
        patcher = mock.patch.object(config, "_USER_CONFIG", self.cfg)
        patcher.start()
        self.addCleanup(patcher.stop)
        config._cache.clear()
        self.addCleanup(config._cache.clear)

    def _mode(self) -> int:
        return stat.S_IMODE(os.stat(self.cfg).st_mode)

    def _seed(self, text: str, mode: int = 0o644):
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_text(text)
        os.chmod(self.cfg, mode)

    def test_new_file_is_private(self):
        config.set_user_config("SPOTIFY_REFRESH_TOKEN", "secret")

        self.assertEqual(self._mode(), 0o600)
        self.assertIn("SPOTIFY_REFRESH_TOKEN=secret", self.cfg.read_text())

    def test_existing_world_readable_file_is_tightened_on_read(self):
        self._seed("SPOTIFY_REFRESH_TOKEN=secret\n", mode=0o644)

        config.user_config()

        self.assertEqual(self._mode(), 0o600)

    def test_existing_file_is_tightened_on_get(self):
        self._seed("MUSIC_DIR=/music\n", mode=0o644)

        config.get("DEFINITELY_UNSET_KEY")

        self.assertEqual(self._mode(), 0o600)

    def test_write_preserves_other_lines(self):
        self._seed("MUSIC_DIR=/music\nSPOTIFY_REFRESH_TOKEN=old\n")

        config.set_user_config("SPOTIFY_REFRESH_TOKEN", "new")

        text = self.cfg.read_text()
        self.assertIn("MUSIC_DIR=/music", text)
        self.assertIn("SPOTIFY_REFRESH_TOKEN=new", text)
        self.assertNotIn("old", text)
        self.assertEqual(self._mode(), 0o600)

    def test_multiple_values_written_in_one_private_file(self):
        config.update_user_config({
            "NAVIDROME_URL": "http://nd",
            "NAVIDROME_USER": "u",
            "NAVIDROME_PASSWORD": "p",
        })

        cfg = config.user_config()
        self.assertEqual(cfg["NAVIDROME_URL"], "http://nd")
        self.assertEqual(cfg["NAVIDROME_USER"], "u")
        self.assertEqual(cfg["NAVIDROME_PASSWORD"], "p")
        self.assertEqual(self._mode(), 0o600)

    def test_write_failure_leaves_original_and_no_temp(self):
        self._seed("KEEP=1\n", mode=0o600)

        with mock.patch.object(config.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                config.set_user_config("NEW", "value")

        self.assertEqual(self.cfg.read_text(), "KEEP=1\n")
        leftovers = sorted(p.name for p in self.cfg.parent.iterdir())
        self.assertEqual(leftovers, ["config"])


class CredentialConsumersTest(UserConfigTest):
    """The Spotify / Navidrome / downloader helpers share the same file."""

    def test_spotify_round_trip_is_private(self):
        from musiq import spotify

        spotify._write_config_value("SPOTIFY_REFRESH_TOKEN", "tok")

        self.assertEqual(spotify._read_config_value("SPOTIFY_REFRESH_TOKEN"), "tok")
        self.assertEqual(self._mode(), 0o600)

    def test_navidrome_round_trip_is_private(self):
        from musiq import navidrome

        navidrome._save_navidrome_config("http://nd", "u", "p")

        self.assertEqual(navidrome._load_navidrome_config(), ("http://nd", "u", "p"))
        self.assertEqual(self._mode(), 0o600)

    def test_downloader_reads_shared_config(self):
        from musiq import downloader

        config.set_user_config("YTDLP_COOKIES_BROWSER", "firefox")

        self.assertEqual(
            downloader._load_config().get("YTDLP_COOKIES_BROWSER"), "firefox"
        )


if __name__ == "__main__":
    unittest.main()
