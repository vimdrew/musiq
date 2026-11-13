"""Embed playlist resolution drops tracks with no resolvable title.

The embed fallback used to invent an "Unknown" title for any track whose
metadata couldn't be fetched, which then flowed into the download pipeline
as a nameless file. Those tracks are now skipped (with a warning) and
counted in the summary line.
"""

import contextlib
import unittest
from unittest import mock

from musiq import spotify


def _embed_data(track_list):
    return {
        "props": {
            "pageProps": {
                "state": {
                    "data": {
                        "entity": {
                            "name": "My Playlist",
                            "trackList": track_list,
                            "visualIdentity": {},
                        }
                    }
                }
            }
        }
    }


_PREVIEW = [
    {"uri": "spotify:track:t1", "title": "Song One", "subtitle": "Artist"},
    {"uri": "spotify:track:t2", "title": ""},
]

_META = {
    "t1": {"title": "Song One", "artist": "Artist", "duration_ms": 1000},
}


class EmbedDropsUntitledTracksTest(unittest.TestCase):
    def _resolve(self, meta_by_id, *, track_list=_PREVIEW, session=True):
        def fake_meta(tid):
            return meta_by_id.get(tid)

        with contextlib.ExitStack() as stack:
            stack.enter_context(
                mock.patch.object(
                    spotify, "_resolve_playlist_from_api",
                    side_effect=Exception("no api"),
                )
            )
            stack.enter_context(
                mock.patch.object(
                    spotify, "fetch_next_data",
                    return_value=_embed_data(track_list),
                )
            )
            stack.enter_context(
                mock.patch.object(
                    spotify, "_embed_session",
                    return_value=({"accessToken": "tok"} if session else None),
                )
            )
            stack.enter_context(
                mock.patch.object(
                    spotify, "_spclient_track_uris",
                    return_value=(2, ["spotify:track:t1", "spotify:track:t2"]),
                )
            )
            stack.enter_context(
                mock.patch.object(
                    spotify, "_track_embed_metadata", side_effect=fake_meta
                )
            )
            vp = stack.enter_context(mock.patch.object(spotify, "vprint"))

            result = spotify.resolve_playlist_tracks(
                "https://open.spotify.com/playlist/abc", no_itunes=True
            )
        return result, vp

    def test_missing_metadata_track_is_dropped(self):
        result, vp = self._resolve(dict(_META, t2=None))

        self.assertEqual([t["id"] for t in result[1]], ["t1"])
        self.assertTrue(
            any("Skipping track t2" in str(c) for c in vp.call_args_list)
        )

    def test_unknown_title_track_is_dropped(self):
        result, _ = self._resolve(
            dict(_META, t2={"title": "Unknown", "artist": "Artist"})
        )

        self.assertEqual([t["id"] for t in result[1]], ["t1"])

    def test_preview_only_path_drops_untitled(self):
        result, vp = self._resolve(dict(_META, t2=None), session=False)

        self.assertEqual([t["id"] for t in result[1]], ["t1"])
        self.assertTrue(
            any("Skipping track t2" in str(c) for c in vp.call_args_list)
        )

    def test_all_tracks_dropped_raises(self):
        untitled = [
            {"uri": "spotify:track:t1", "title": ""},
            {"uri": "spotify:track:t2", "title": ""},
        ]
        with self.assertRaises(spotify.SpotifyError):
            self._resolve({"t1": None, "t2": None}, track_list=untitled)


if __name__ == "__main__":
    unittest.main()
