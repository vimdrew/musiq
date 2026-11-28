import json
import os
import sys
import traceback
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from musiq.spotify import (
    extract_id_and_type,
    resolve_track,
    fetch_next_data,
    _navigate_entity,
    _extract_track_from_entity,
    _enrich_with_og,
    _spotify_client,
)
from musiq.itunes import fetch_metadata as itunes_fetch_metadata
from musiq.deezer import fetch_track_metadata as deezer_fetch_track_metadata
from musiq.musicbrainz import confirm_metadata, recording_metadata
from musiq.lastfm import fetch_track_info as lastfm_fetch_track_info
from musiq.downloader import _resolve_metadata

URLS = [
    "https://open.spotify.com/track/4Vsj0VZm7gFAdMMfZu2Uig",
    "https://open.spotify.com/track/0RyK2A6IIMf4vY5k9gEyZN",
    "https://open.spotify.com/track/2cMdapfTy53lhtfdFQGMIm",
    "https://open.spotify.com/track/0khdaccXqOnFQimOHmECK2",
    # Q4: compilation/reissue shares ISRC with original
    "https://open.spotify.com/track/55OdqrG8WLmsYyY1jijD9b",  # Young Thug - Wyclef Jean (JEFFERY)
    "https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b",  # The Weeknd - Blinding Lights
    "https://open.spotify.com/track/2WfaOiMkCvy7F5fcp2zZ8L",  # a-ha - Take On Me
]

def safe(call, *a, **kw):
    try:
        return {"ok": True, "data": call(*a, **kw), "error": None}
    except Exception as e:
        return {"ok": False, "data": None, "error": f"{type(e).__name__}: {e}"}

def spotify_embed_path(sid):
    try:
        data = fetch_next_data("track", sid)
        entity = _navigate_entity(data)
        if not entity:
            return {"ok": False, "data": None, "error": "entity not found"}
        result = _extract_track_from_entity(entity, sid)
        _enrich_with_og(result, sid)
        return {"ok": True, "data": result, "error": None}
    except Exception as e:
        return {"ok": False, "data": None, "error": f"{type(e).__name__}: {e}"}

# --- Tidal ---
TIDAL_CLIENT_ID = os.environ.get("TIDAL_CLIENT_ID")
TIDAL_CLIENT_SECRET = os.environ.get("TIDAL_CLIENT_SECRET")

_token_cache = {"t": None}
def tidal_token():
    if _token_cache["t"]: return _token_cache["t"], None
    if not (TIDAL_CLIENT_ID and TIDAL_CLIENT_SECRET):
        return None, "missing creds"
    data = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": TIDAL_CLIENT_ID,
        "client_secret": TIDAL_CLIENT_SECRET,
    }).encode()
    req = urllib.request.Request("https://auth.tidal.com/v1/oauth2/token", data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            _token_cache["t"] = json.load(resp).get("access_token")
            return _token_cache["t"], None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"

def tidal_get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.api+json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)

def norm(s):
    return (s or "").strip().lower()

def tidal_lookup(artist, title, isrc=None):
    token, err = tidal_token()
    if not token:
        return {"ok": False, "skipped": True, "error": err}
    out = {"ok": True, "skipped": False, "candidates": [], "canonical": None}
    try:
        q = urllib.parse.urlencode({"countryCode": "US", "filter[query]": f"{artist} {title}", "include": "tracks,albums,artists"})
        search = tidal_get("https://openapi.tidal.com/v2/searchResults?" + q, token)
        inc = {(it["type"], it["id"]): it for it in search.get("included", [])}
        track_refs = []
        if search.get("data"):
            track_refs = search["data"][0].get("relationships", {}).get("tracks", {}).get("data", [])
        out["raw_search_track_count"] = len(track_refs)
        # shortlist: prefer title match, but also try to include same-ISRC appearances
        want_t = norm(title)
        shortlisted = []
        for ref in track_refs:
            t = inc.get(("tracks", ref["id"]), {})
            a = t.get("attributes", {})
            tt = norm(a.get("title"))
            if want_t and (want_t in tt or tt in want_t):
                shortlisted.append(ref["id"])
        if not shortlisted:
            shortlisted = [r["id"] for r in track_refs[:12]]
        # keep unique order, cap initial fetch
        seen_ids = set()
        shortlisted = [x for x in shortlisted if not (x in seen_ids or seen_ids.add(x))][:12]

        candidates = []
        def fetch_candidate(tid):
            tr = tidal_get(f"https://openapi.tidal.com/v2/tracks/{tid}?" + urllib.parse.urlencode({"countryCode":"US","include":"albums,artists"}), token)
            tattrs = tr["data"]["attributes"]
            album = None; artists=[]
            for it in tr.get("included", []):
                if it["type"]=="albums": album = it
                if it["type"]=="artists": artists.append(it["attributes"].get("name"))
            album_detail = None; art = None; track_meta_in_album = None
            if album:
                aid = album["id"]
                alb = tidal_get(f"https://openapi.tidal.com/v2/albums/{aid}?"+urllib.parse.urlencode({"countryCode":"US","include":"coverArt,items,artists"}), token)
                album_detail = alb["data"]["attributes"]
                for it in alb.get("included", []):
                    if it["type"]=="artworks": art = it.get("attributes")
                for item in alb["data"].get("relationships",{}).get("items",{}).get("data",[]):
                    if item.get("id")==tid:
                        track_meta_in_album = item.get("meta")
            return {
                "track_id": tid,
                "title": tattrs.get("title"),
                "isrc": tattrs.get("isrc"),
                "duration": tattrs.get("duration"),
                "explicit": tattrs.get("explicit"),
                "popularity": tattrs.get("popularity"),
                "artists": artists,
                "album_id": album["id"] if album else None,
                "album_title": album_detail.get("title") if album_detail else None,
                "release_date": album_detail.get("releaseDate") if album_detail else None,
                "album_type": album_detail.get("albumType") if album_detail else None,
                "barcode": album_detail.get("barcodeId") if album_detail else None,
                "track_number": (track_meta_in_album or {}).get("trackNumber"),
                "volume_number": (track_meta_in_album or {}).get("volumeNumber"),
                "total_tracks": album_detail.get("numberOfItems") if album_detail else None,
                "cover_files": (art or {}).get("files") if art else None,
            }

        for tid in shortlisted:
            candidates.append(fetch_candidate(tid))

        # If we know target ISRC (from spotify base or seen), include all search refs with that ISRC
        target_isrc = isrc
        if not target_isrc:
            # prefer most common isrc among plausible title matches
            counts = {}
            for c in candidates:
                if c.get("isrc"): counts[c["isrc"]] = counts.get(c["isrc"], 0) + 1
            if counts:
                target_isrc = max(counts, key=counts.get)
        if target_isrc:
            have = {(c.get("isrc"), c.get("album_id")) for c in candidates}
            extra = []
            for ref in track_refs:
                if ref["id"] in [c["track_id"] for c in candidates]:
                    continue
                try:
                    c = fetch_candidate(ref["id"])
                except Exception:
                    continue
                if c.get("isrc") == target_isrc and (c.get("isrc"), c.get("album_id")) not in have:
                    extra.append(c)
                    have.add((c.get("isrc"), c.get("album_id")))
                if len(extra) >= 6:
                    break
            candidates.extend(extra)

        # dedupe by (track_id, album_id)
        uniq = {}
        for c in candidates:
            uniq[(c.get("track_id"), c.get("album_id"))] = c
        candidates = list(uniq.values())
        out["candidates"] = candidates
        pool = candidates
        if isrc:
            m = [c for c in pool if c.get("isrc")==isrc]
            if m: pool = m
        elif target_isrc:
            m = [c for c in pool if c.get("isrc")==target_isrc]
            if m: pool = m
        def score(c):
            rd = c.get("release_date") or "9999-99-99"
            at = c.get("album_type") or ""
            is_album = 0 if at == "ALBUM" else 1
            tm = 0 if norm(c.get("title"))==want_t else 1
            return (rd, is_album, tm)
        if pool:
            out["canonical"] = sorted(pool, key=score)[0]
        elif candidates:
            out["canonical"] = sorted(candidates, key=score)[0]
    except Exception as e:
        out["ok"] = False
        out["error"] = f"{type(e).__name__}: {e}"
        out["tb"] = traceback.format_exc()
    return out


results = []
for url in URLS:
    kind, sid = extract_id_and_type(url)
    entry = {"url": url.split("?")[0], "spotify_id": sid, "providers": {}, "notes": []}

    api_res = None
    if _spotify_client.configured:
        api_res = safe(_spotify_client.get_track, sid)
        if api_res["ok"] and api_res["data"]:
            from musiq.spotify import _api_to_track_dict
            entry["providers"]["spotify_api_direct"] = {"ok": True, "data": _api_to_track_dict(api_res["data"], sid)}
        else:
            entry["providers"]["spotify_api_direct"] = api_res
    else:
        entry["providers"]["spotify_api_direct"] = {"ok": False, "skipped": True, "error": "Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET)"}

    entry["providers"]["spotify_resolve"] = safe(resolve_track, url)
    entry["providers"]["spotify_embed"] = spotify_embed_path(sid)

    base = None
    for k in ["spotify_api_direct", "spotify_resolve", "spotify_embed"]:
        v = entry["providers"].get(k)
        if v and v.get("ok") and v.get("data"):
            base = v["data"]; base_src=k; break
    else:
        base_src = None
    artist = (base or {}).get("artist") or (", ".join((base or {}).get("artists") or []))
    title = (base or {}).get("title") or ""
    album = (base or {}).get("album") or ""
    isrc = (base or {}).get("isrc") or ""
    entry["base"] = {"artist": artist, "title": title, "album": album, "isrc": isrc, "source": base_src}

    it = safe(itunes_fetch_metadata, artist, title) if artist and title else {"ok": False, "error": "no artist/title"}
    entry["providers"]["itunes"] = it
    dz = safe(deezer_fetch_track_metadata, artist, title) if artist and title else {"ok": False, "error": "no artist/title"}
    entry["providers"]["deezer"] = dz
    entry["providers"]["musicbrainz_isrc"] = safe(confirm_metadata, isrc, title, album, (it.get("data") or {}).get("genre") if it.get("ok") else None, (base or {}).get("duration_ms"), "itunes") if isrc else {"ok": False, "skipped": True, "error": "no isrc"}
    entry["providers"]["musicbrainz_artist_title"] = safe(recording_metadata, artist, title, album) if artist and title else {"ok": False, "error": "no artist/title"}
    entry["providers"]["lastfm"] = safe(lastfm_fetch_track_info, artist, title) if artist and title else {"ok": False, "error": "no artist/title"}
    entry["providers"]["tidal"] = tidal_lookup(artist, title, isrc if isrc else None)

    meta = dict(base or {})
    itunes_meta = it.get("data") or {}
    deezer_meta = dz.get("data") or {}
    try:
        picked_album, picked_cover, picked_genre, picked_year = _resolve_metadata(meta, itunes_meta, deezer_meta, title)
        entry["musiq_pick"] = {"album": picked_album, "cover_url": picked_cover, "genre": picked_genre, "year": picked_year}
    except Exception as e:
        entry["musiq_pick"] = {"error": f"{type(e).__name__}: {e}"}
    results.append(entry)
    print('done', url, file=sys.stderr)

out_path = ROOT / "scratch" / "provider_probe.json"
out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str))
print(f"Wrote {out_path}")
