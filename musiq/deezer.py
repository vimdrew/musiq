"""Deezer API client — public catalog lookups for `musiq retag`.

Deezer's public API needs no auth, unlike Tidal/Qobuz/Amazon. Search is
free-text only (field-scoped queries are unreliable), so candidates are
ranked locally by artist + title similarity. Deezer tracks don't expose
genre or a full release date in the search payload, so the matching
track's album is fetched to supply genre + release year.

Read-only, never raises.
"""

import threading
import time

import requests
from rapidfuzz import fuzz

from musiq.display import vprint
from musiq.utils import artist_match as artist_match_confidence

_API_ROOT = "https://api.deezer.com"
_TIMEOUT = 10

# Deezer's public API allows ~50 requests per 5 seconds. Space calls to
# ~8/sec so album batches and parallel download workers never get
# throttled mid-run (mirrors the rate-limit workarounds used for the
# Spotify/YouTube calls elsewhere in this codebase).
_MIN_REQUEST_INTERVAL = 0.12
_RATE_LOCK = threading.Lock()
_last_request_at = 0.0

# Album detail shares one payload per album across tracks; cache it so
# a 20-track album batch only pays for a single album request.
_ALBUM_DETAIL_CACHE: dict[int | str, dict] = {}
_ALBUM_CACHE_LOCK = threading.Lock()


def _get(url: str, params: dict | None = None) -> requests.Response:
    global _last_request_at
    with _RATE_LOCK:
        wait = _MIN_REQUEST_INTERVAL - (time.monotonic() - _last_request_at)
        if wait > 0:
            time.sleep(wait)
        _last_request_at = time.monotonic()
    return requests.get(url, params=params, timeout=_TIMEOUT)


def _empty() -> dict:
    return {
        "ok": False,
        "confidence": 0.0,
        "title": "",
        "artist": "",
        "album": "",
        "year": "",
        "genre": "",
        "track_num": 0,
        "duration_ms": 0,
        "artwork_url": "",
        "id": "",
        "url": "",
        "error": "",
        "isrc": "",
        "release_date": "",
        "disk_number": 0,
        "explicit": False,
        "album_id": "",
        "album_type": "",
    }


def _title_ratio(candidate: str, wanted: str) -> float:
    c = (candidate or "").strip().lower()
    w = (wanted or "").strip().lower()
    if c == w:
        return 1.0
    return fuzz.token_set_ratio(c, w) / 100.0


def _search_tracks(artist: str, title: str) -> list[dict]:
    try:
        resp = _get(
            f"{_API_ROOT}/search",
            params={"q": f"{artist} {title}"},
        )
        resp.raise_for_status()
        return [r for r in resp.json().get("data") or [] if isinstance(r, dict)]
    except Exception as exc:
        vprint(f"[dim][deezer] Search failed: {exc}[/dim]")
        return []


def _album_detail(album_id: int | str) -> dict:
    key = int(album_id) if str(album_id).isdigit() else str(album_id)
    with _ALBUM_CACHE_LOCK:
        if key in _ALBUM_DETAIL_CACHE:
            return _ALBUM_DETAIL_CACHE[key]
    try:
        resp = _get(f"{_API_ROOT}/album/{album_id}")
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return {}
    with _ALBUM_CACHE_LOCK:
        if key not in _ALBUM_DETAIL_CACHE:
            _ALBUM_DETAIL_CACHE[key] = data
    return data


def _genre_from_album(album: dict) -> str:
    for g in (album.get("genres") or {}).get("data") or []:
        name = (g or {}).get("name") or ""
        if name:
            return name
    return ""


def _year_from(date_str: str) -> str:
    return (date_str or "").strip()[:4]


def fetch_track_metadata(artist: str, title: str, duration_ms: int | None = None) -> dict:
    """Look up track metadata on Deezer. Never raises.

    Returns a dict with keys: ok, confidence, title, artist, album, year,
    genre, track_num, duration_ms, artwork_url, id, url, error, isrc,
    release_date, disk_number, explicit, album_id, album_type. `ok` is
    True when a plausible hit was found; `confidence` is the min of the
    artist and title match (0..1) and is used to gate genre/album use.
    When ``duration_ms`` is provided, candidates whose duration differs by
    more than 2s are rejected.
    """
    result = _empty()
    if not artist or not title:
        result["error"] = "no artist/title to search"
        return result

    hits = _search_tracks(artist, title)
    if duration_ms is not None:
        hits = [
            r for r in hits
            if abs((r.get("duration") or 0) * 1000 - duration_ms) <= 2000
        ]
    if not hits:
        result["error"] = "no search results"
        return result

    ranked = sorted(
        hits,
        key=lambda r: (
            artist_match_confidence(artist, ((r.get("artist") or {}).get("name") or ""))
            + _title_ratio(r.get("title") or "", title)
        )
        / 2,
        reverse=True,
    )
    hit = ranked[0]

    artist_conf = artist_match_confidence(artist, ((hit.get("artist") or {}).get("name") or ""))
    title_ratio = _title_ratio(hit.get("title") or "", title)
    confidence = min(artist_conf, title_ratio)

    album = _album_detail(((hit.get("album") or {}).get("id") or 0))

    hit_album = hit.get("album") or {}
    release_date = (album.get("release_date") or hit.get("release_date") or "")
    album_id = album.get("id") or hit_album.get("id") or 0
    album_type = album.get("record_type") or album.get("type") or hit_album.get("type") or ""
    result.update(
        {
            "ok": True,
            "confidence": confidence,
            "title": hit.get("title") or "",
            "artist": ((hit.get("artist") or {}).get("name") or ""),
            "album": album.get("title") or (hit_album.get("title") or ""),
            "year": _year_from(release_date),
            "genre": _genre_from_album(album),
            "track_num": hit.get("track_position") or 0,
            "duration_ms": (hit.get("duration") or 0) * 1000,
            "artwork_url": hit_album.get("cover_xl") or "",
            "id": str(hit.get("id") or ""),
            "url": f"https://www.deezer.com/track/{hit.get('id')}" if hit.get("id") else "",
            "isrc": hit.get("isrc") or "",
            "release_date": release_date,
            "disk_number": hit.get("disk_number") or 0,
            "explicit": bool(hit.get("explicit_lyrics")),
            "album_id": str(album_id) if album_id else "",
            "album_type": album_type or "",
        }
    )
    return result