import os
import threading

import requests

from musiq.display import console

# Characters that separate a title from a qualifier suffix, e.g.
# "Song (feat. X)", "Song [Remix]", "Song - Remastered".
_TITLE_SUFFIX_SEP = " ([{-–—/,:"

# Album batches and parallel workers routinely look up the same
# (artist, title) more than once; the catalog answer doesn't change within
# a run, so remember it. Keyed by country (and source duration when used
# for candidate filtering) too, since that changes results.
_METADATA_CACHE: dict[tuple, dict] = {}
_METADATA_CACHE_LOCK = threading.Lock()


def _score_result(result: dict, title: str, artist: str) -> int:
    score = 0
    collection = result.get("collectionName", "")
    track = result.get("trackName", "")

    if collection.endswith("- Single"):
        score -= 10
    if collection.endswith("- EP"):
        score -= 5

    for word in ["Live", "Remix", "Karaoke", "Tribute", "Cover"]:
        if word.lower() in collection.lower():
            score -= 8

    if track.lower() == title.lower():
        score += 5
    elif (
        title
        and track.lower().startswith(title.lower())
        and track[len(title):len(title) + 1] in _TITLE_SUFFIX_SEP
    ):
        # Partial credit when only a qualifier ("feat.", "Remix", ...) was
        # appended, so legitimate variants are not rejected.
        score += 3

    if result.get("artistName", "").lower() == artist.lower():
        score += 3

    return score


def _confidence(result: dict, title: str, artist: str) -> float:
    """Normalise ``_score_result`` to 0..1 for a single result.

    Scored against a synthetic probe carrying only the track and artist
    names, so a legitimate match sitting on a remix/cover *album* is not
    penalised by the collection-name heuristics that only exist to rank
    candidates.
    """
    probe = {
        "trackName": result.get("trackName", ""),
        "artistName": result.get("artistName", ""),
    }
    perfect = _score_result({"trackName": title, "artistName": artist}, title, artist)
    if perfect <= 0:
        return 0.0
    return max(0.0, min(1.0, _score_result(probe, title, artist) / perfect))


def _itunes_country() -> str:
    return os.environ.get("MUSIQ_ITUNES_COUNTRY", "US")


def fetch_metadata(artist: str, title: str, duration_ms: int | None = None) -> dict:
    country = _itunes_country()
    key = (artist, title, country, duration_ms)
    with _METADATA_CACHE_LOCK:
        cached = _METADATA_CACHE.get(key)
    if cached is not None:
        return dict(cached)

    result = _fetch_metadata_uncached(artist, title, country, duration_ms=duration_ms)
    with _METADATA_CACHE_LOCK:
        _METADATA_CACHE[key] = result
    return dict(result)


def _fetch_metadata_uncached(artist: str, title: str, country: str, duration_ms: int | None = None) -> dict:
    try:
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={
                "term": f"{artist} {title}",
                "entity": "song",
                "limit": 5,
                "country": country,
            },
            timeout=10,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if duration_ms is not None:
            results = [
                r for r in results
                if abs((r.get("trackTimeMillis") or 0) - duration_ms) <= 2000
            ]
        if results:
            best = max(results, key=lambda r: _score_result(r, title, artist))
            meta = _extract(best)
            meta["confidence"] = _confidence(best, title, artist)
            return meta
    except Exception:
        pass
    return {"genre": "", "year": "", "artwork_url": "", "album": "", "confidence": 0.0}


def _extract(r: dict) -> dict:
    artwork = (r.get("artworkUrl100") or "").replace("100x100", "1200x1200")
    year = ""
    rd = r.get("releaseDate", "")
    if rd and len(rd) >= 4:
        year = rd[:4]
    return {
        "genre": r.get("primaryGenreName", ""),
        "year": year,
        "artwork_url": artwork,
        "album": r.get("collectionName", ""),
    }


def search_itunes(query: str) -> list[dict]:
    try:
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={"term": query, "entity": "song", "limit": 10, "country": "US"},
            timeout=10,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        return [
            {
                "id": str(r.get("trackId", "")),
                "title": r.get("trackName", ""),
                "artist": r.get("artistName", ""),
                "artists": [r.get("artistName", "")],
                "album": r.get("collectionName", ""),
                "duration_ms": r.get("trackTimeMillis", 0) or 0,
                "cover_url": (r.get("artworkUrl100") or "").replace("100x100", "1200x1200"),
            }
            for r in results
        ]
    except Exception as exc:
        console.print(f"[red]Search failed: {exc}[/red]")
        return []
