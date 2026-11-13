"""Private / inaccessible playlist handling on the client-credentials path.

``musiq download <playlist>`` resolves through ``resolve_playlist``, which
uses the app (client-credentials) token and then the public embed scraper.
A private playlist must fail loudly rather than come back as an empty list
or a silently truncated one.
"""

import io
import unittest
from unittest import mock

from rich.console import Console

from musiq import spotify


class ResolvePlaylistAccessTest(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        patcher = mock.patch.object(
            spotify, "console", Console(file=self.out, width=120)
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _resolve(self, *, api, embed=None):
        with (
            mock.patch.object(
                spotify._spotify_client, "get_playlist", return_value=api
            ),
            mock.patch.object(
                spotify, "_resolve_collection_from_embed", return_value=embed
            ),
        ):
            return spotify.resolve_playlist(
                "https://open.spotify.com/playlist/abc"
            )

    def test_inaccessible_playlist_returns_none_with_clear_error(self):
        """API 403 + embed miss → None (not []), with an explicit message."""
        result = self._resolve(api=None, embed=None)

        self.assertIsNone(result)
        text = self.out.getvalue()
        self.assertIn("private or inaccessible", text)

    def test_api_answer_without_tracks_returns_none_with_clear_error(self):
        """API 200 but no playable tracks → None, not a silent empty list."""
        result = self._resolve(api={"tracks": {"items": [], "total": 0}})

        self.assertIsNone(result)
        self.assertIn("private or inaccessible", self.out.getvalue())

    def test_readable_playlist_returns_every_track(self):
        """A readable playlist still returns its tracks without the error."""
        api = {
            "tracks": {
                "items": [
                    {
                        "track": {
                            "id": "t1",
                            "name": "Song",
                            "artists": [{"name": "Artist"}],
                            "album": {"name": "Album", "release_date": "2020-01-01", "images": []},
                            "track_number": 1,
                            "duration_ms": 1000,
                        }
                    }
                ],
                "next": None,
            }
        }
        result = self._resolve(api=api)

        self.assertEqual([t["id"] for t in result], ["t1"])
        self.assertNotIn("private or inaccessible", self.out.getvalue())


if __name__ == "__main__":
    unittest.main()
