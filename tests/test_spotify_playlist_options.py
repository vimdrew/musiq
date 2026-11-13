"""Playlist resolution honours ``--no-itunes``/``--no-deezer``.

``musiq download <playlist>`` resolves the track list via
``resolve_playlist_tracks``,
whose embed fallback enriches every track with iTunes album info. The
``--no-itunes`` flag must suppress those lookups so the playlist path makes
the same metadata requests as the rest of the download pipeline.
"""

import unittest
from unittest import mock

from musiq import spotify

_EMBED_DATA = {
    "props": {
        "pageProps": {
            "state": {
                "data": {
                    "entity": {
                        "name": "My Playlist",
                        "trackList": [],
                        "visualIdentity": {},
                    }
                }
            }
        }
    }
}


class PlaylistEmbedOptionsTest(unittest.TestCase):
    def _resolve(self, *, no_itunes):
        meta = {
            "title": "Song",
            "artist": "Artist",
            "duration_ms": 1000,
            "cover_url": "cover.jpg",
            "year": "2024",
        }
        with (
            mock.patch.object(
                spotify, "_resolve_playlist_from_api",
                side_effect=Exception("no api"),
            ),
            mock.patch.object(spotify, "fetch_next_data", return_value=_EMBED_DATA),
            mock.patch.object(
                spotify, "_embed_session", return_value={"accessToken": "tok"}
            ),
            mock.patch.object(
                spotify, "_spclient_track_uris",
                return_value=(1, ["spotify:track:t1"]),
            ),
            mock.patch.object(spotify, "_track_embed_metadata", return_value=meta),
            mock.patch("musiq.itunes.fetch_metadata") as fetch,
        ):
            fetch.return_value = {}
            result = spotify.resolve_playlist_tracks(
                "https://open.spotify.com/playlist/abc", no_itunes=no_itunes
            )
        return result, fetch

    def test_no_itunes_makes_zero_itunes_calls(self):
        result, fetch = self._resolve(no_itunes=True)

        fetch.assert_not_called()
        self.assertEqual([t["id"] for t in result[1]], ["t1"])

    def test_itunes_is_called_by_default(self):
        result, fetch = self._resolve(no_itunes=False)

        fetch.assert_called_once_with("Artist", "Song")
        self.assertEqual([t["id"] for t in result[1]], ["t1"])


if __name__ == "__main__":
    unittest.main()
