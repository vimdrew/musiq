"""Tests for Spotify collection pagination and its no-progress guards."""

import unittest
from unittest import mock

from musiq import spotify


def _album_track(tid):
    return {
        "id": tid,
        "name": tid,
        "artists": [{"name": "Artist"}],
        "track_number": 1,
        "duration_ms": 1000,
    }


def _playlist_entry(tid):
    return {
        "track": {
            "id": tid,
            "name": tid,
            "artists": [{"name": "Artist"}],
            "album": {"name": "Album", "release_date": "2020-01-01", "images": []},
            "track_number": 1,
            "duration_ms": 1000,
        }
    }


class PagingItemsTest(unittest.TestCase):
    def test_follows_next_pages(self):
        container = {"items": [_album_track("t1")], "next": "page2"}
        page2 = {"items": [_album_track("t2")], "next": None}
        with mock.patch.object(
            spotify._spotify_client, "get_url", return_value=page2
        ) as get:
            items = spotify._paging_items(container)

        self.assertEqual([i["id"] for i in items], ["t1", "t2"])
        get.assert_called_once_with("page2")

    def test_repeated_next_url_does_not_loop(self):
        container = {"items": [_album_track("t1")], "next": "same"}
        page = {"items": [_album_track("t1")], "next": "same"}
        with mock.patch.object(
            spotify._spotify_client, "get_url", return_value=page
        ) as get:
            spotify._paging_items(container)

        # "same" is seen twice: the second fetch never happens.
        get.assert_called_once()

    def test_empty_page_stops(self):
        container = {"items": [_album_track("t1")], "next": "page2"}
        page2 = {"items": [], "next": "page3"}
        with mock.patch.object(spotify._spotify_client, "get_url", return_value=page2):
            items = spotify._paging_items(container)

        self.assertEqual([i["id"] for i in items], ["t1"])

    def test_missing_container(self):
        self.assertEqual(spotify._paging_items(None), [])


class ApiAlbumPaginationTest(unittest.TestCase):
    def test_album_includes_every_page(self):
        album = {
            "id": "al",
            "name": "Album",
            "release_date": "2020-01-01",
            "images": [],
            "artists": [{"name": "Artist"}],
            "tracks": {"items": [_album_track("t1")], "next": "page2"},
        }
        page2 = {"items": [_album_track("t2")], "next": None}
        with mock.patch.object(spotify._spotify_client, "get_url", return_value=page2):
            tracks = spotify._api_album_to_tracks(album)

        self.assertEqual([t["id"] for t in tracks], ["t1", "t2"])


class ApiPlaylistPaginationTest(unittest.TestCase):
    def test_playlist_includes_every_page(self):
        playlist = {
            "tracks": {"items": [_playlist_entry("t1")], "next": "page2"},
        }
        page2 = {"items": [_playlist_entry("t2")], "next": None}
        with mock.patch.object(spotify._spotify_client, "get_url", return_value=page2):
            tracks = spotify._api_playlist_to_tracks(playlist)

        self.assertEqual([t["id"] for t in tracks], ["t1", "t2"])


class PlaylistApiNoProgressTest(unittest.TestCase):
    def test_repeated_page_stops(self):
        page = {
            "items": [_playlist_entry("t1")],
            "total": 999,
        }
        page_resp = mock.Mock(status_code=200)
        page_resp.raise_for_status = lambda: None
        page_resp.json = lambda: page
        playlist_resp = mock.Mock(status_code=200)
        playlist_resp.raise_for_status = lambda: None
        playlist_resp.json = lambda: {"name": "Playlist"}

        with (
            mock.patch.object(spotify._playlist_auth, "headers", return_value={}),
            mock.patch.object(
                spotify.requests, "get", side_effect=[playlist_resp, page_resp]
            ) as get,
        ):
            name, tracks = spotify._resolve_playlist_from_api("sid")

        self.assertEqual(name, "Playlist")
        self.assertEqual([t["id"] for t in tracks], ["t1"])
        # Playlist metadata + exactly one tracks page; the repeat stopped it.
        self.assertEqual(get.call_count, 2)


class SpclientNoProgressTest(unittest.TestCase):
    def test_repeated_page_stops(self):
        page = {
            "length": 999,
            "contents": {"items": [{"uri": "spotify:track:t1"}]},
        }
        resp = mock.Mock(status_code=200)
        resp.json = lambda: page

        with mock.patch.object(spotify.requests, "get", return_value=resp) as get:
            total, uris = spotify._spclient_track_uris("sid", "token")

        self.assertEqual(total, 999)
        self.assertEqual(uris, ["spotify:track:t1"])
        self.assertEqual(get.call_count, 2)


if __name__ == "__main__":
    unittest.main()
