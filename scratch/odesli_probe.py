import json
import os
import sys
import time
import traceback
import urllib.parse
import urllib.request
from pathlib import Path

URLS = [
    "https://open.spotify.com/track/4Vsj0VZm7gFAdMMfZu2Uig",
    "https://open.spotify.com/track/0RyK2A6IIMf4vY5k9gEyZN",
    "https://open.spotify.com/track/2cMdapfTy53lhtfdFQGMIm",
    "https://open.spotify.com/track/0khdaccXqOnFQimOHmECK2",
    "https://open.spotify.com/track/55OdqrG8WLmsYyY1jijD9b",
    "https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b",
    "https://open.spotify.com/track/2WfaOiMkCvy7F5fcp2zZ8L",
]

FALLBACK = {
    "4Vsj0VZm7gFAdMMfZu2Uig": {"deezer_id": "4369979511", "tidal_id": "569970929", "tidal_isrc": "QT6G92551746"},
    "0RyK2A6IIMf4vY5k9gEyZN": {"deezer_id": "1449059082", "tidal_id": "192500091", "tidal_isrc": "USAT22104267"},
    "2cMdapfTy53lhtfdFQGMIm": {"deezer_id": "2952512271", "tidal_id": "379387587", "tidal_isrc": "TLVEM2467017"},
    "0khdaccXqOnFQimOHmECK2": {"deezer_id": "3277805331", "tidal_id": "421037627", "tidal_isrc": "QZNWV2436315"},
    "55OdqrG8WLmsYyY1jijD9b": {"deezer_id": "130914062", "tidal_id": "64240234", "tidal_isrc": "USAT21602475"},
    "0VjIjW4GlUZAMYd2vXMi3b": {"deezer_id": "908604612", "tidal_id": "125155092", "tidal_isrc": "USUG11904251"},
    "2WfaOiMkCvy7F5fcp2zZ8L": {"deezer_id": "432951302", "tidal_id": "349291501", "tidal_isrc": "USWB10403931"},
}

GROUND_TRUTH = {
    "4Vsj0VZm7gFAdMMfZu2Uig": "Coordinates°",
    "0RyK2A6IIMf4vY5k9gEyZN": "Haitian Boy Kodak",
    "2cMdapfTy53lhtfdFQGMIm": "disorder",
    "0khdaccXqOnFQimOHmECK2": "OI!",
    "55OdqrG8WLmsYyY1jijD9b": "JEFFERY",
}

def req_json(url, headers=None, data=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {}, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        ct = r.headers.get('Content-Type','')
        try:
            return json.loads(raw.decode('utf-8', 'replace'))
        except Exception:
            return {"_raw": raw.decode('utf-8', 'replace'), "_content_type": ct}

def http_get_json(url, headers=None, timeout=30, retries=5):
    delay = 1.0
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return {"ok": True, "status": r.status, "data": json.loads(r.read().decode('utf-8', 'replace'))}
        except urllib.error.HTTPError as e:
            body = None
            try:
                body = e.read().decode('utf-8', 'replace')
            except Exception:
                pass
            if e.code == 429 and attempt < retries - 1:
                ra = e.headers.get('Retry-After')
                sleep_s = float(ra) if ra and ra.isdigit() else delay
                time.sleep(sleep_s)
                delay = min(delay * 2, 30)
                continue
            return {"ok": False, "status": e.code, "error": str(e), "body": body}
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(delay)
                delay = min(delay * 2, 10)
                continue
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()}
    return {"ok": False, "error": "retries exhausted"}

# --- Tidal ---
def tidal_token():
    cid = os.environ.get("TIDAL_CLIENT_ID")
    cs = os.environ.get("TIDAL_CLIENT_SECRET")
    if not cid or not cs:
        return None, "missing TIDAL_CLIENT_ID/TIDAL_CLIENT_SECRET in env"
    data = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": cid, "client_secret": cs}).encode()
    try:
        req = urllib.request.Request("https://auth.tidal.com/v1/oauth2/token", data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r).get("access_token"), None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"

def tidal_get(url, token):
    return http_get_json(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.api+json"})

# --- MusicBrainz ---
MB_UA = {"User-Agent": "musiq-probe/1.0 (metadata investigation)"}
def mb_get(url):
    return http_get_json(url, headers=MB_UA, timeout=30)

results = []
token, token_err = tidal_token()

for url in URLS:
    sid = url.rstrip('/').split('/')[-1]
    entry = {"spotify_url": url, "spotify_id": sid, "ground_truth": GROUND_TRUTH.get(sid), "providers": {}, "notes": []}
    print(f"\n=== {url} ===", flush=True)

    # 1) Odesli
    odesli_url = "https://api.song.link/v1-alpha.1/links?" + urllib.parse.urlencode({"url": url})
    o = http_get_json(odesli_url)
    entry["providers"]["odesli"] = o
    odata = (o.get("data") or {}) if o.get("ok") else {}
    links_by_platform = odata.get("linksByPlatform") or {}
    entities = odata.get("entitiesByUniqueId") or {}
    o_ids = {
        "deezer": (links_by_platform.get("deezer") or {}).get("entityUniqueId"),
        "appleMusic": (links_by_platform.get("appleMusic") or {}).get("entityUniqueId"),
        "tidal": (links_by_platform.get("tidal") or {}).get("entityUniqueId"),
        "youtubeMusic": (links_by_platform.get("youtubeMusic") or {}).get("entityUniqueId"),
    }
    o_entities = {k: (entities.get(v) if v else None) for k,v in o_ids.items()}
    entry["odesli_entity_ids"] = o_ids
    entry["odesli_entities"] = o_entities
    print("Odesli IDs:", json.dumps(o_ids, ensure_ascii=False), "status=", o.get("status"), o.get("error"), flush=True)

    fb = FALLBACK.get(sid, {})
    if not o_entities.get("deezer") and fb.get("deezer_id"):
        o_entities["deezer"] = {"id": fb["deezer_id"], "fallback": "provider_probe.json/musiq deezer id"}
        o_ids["deezer"] = f"DEEZER_SONG::{fb['deezer_id']}"
        entry["notes"].append("Odesli unavailable/empty; used fallback Deezer ID from prior probe")
    if not o_entities.get("tidal") and fb.get("tidal_id"):
        o_entities["tidal"] = {"id": fb["tidal_id"], "isrc_hint": fb.get("tidal_isrc"), "fallback": "provider_probe.json tidal canonical"}
        o_ids["tidal"] = f"TIDAL_SONG::{fb['tidal_id']}"
        entry["notes"].append("Odesli unavailable/empty; used fallback Tidal ID/ISRC from prior probe")

    # 2) Deezer raw
    dz = None
    dz_id = None
    if o_entities.get("deezer"):
        dz_id = o_entities["deezer"].get("id") or (o_ids["deezer"] or "").split(":")[-1]
    if dz_id:
        dz = http_get_json(f"https://api.deezer.com/track/{dz_id}")
        if dz.get("ok"):
            d = dz["data"]
            dz["extracted"] = {
                "id": d.get("id"), "isrc": d.get("isrc"), "release_date": d.get("release_date"),
                "album": d.get("album"), "album_title": (d.get("album") or {}).get("title"),
                "album_type": (d.get("album") or {}).get("type"), "album_id": (d.get("album") or {}).get("id"),
                "disk_number": d.get("disk_number"), "track_position": d.get("track_position"),
                "explicit_lyrics": d.get("explicit_lyrics"), "duration": d.get("duration"), "title": d.get("title"),
            }
    entry["providers"]["deezer_raw"] = dz

    # 3) iTunes lookup
    it = None
    am = o_entities.get("appleMusic")
    am_id = am.get("id") if am else None
    if am_id:
        it = http_get_json("https://itunes.apple.com/lookup?" + urllib.parse.urlencode({"id": am_id, "entity": "song"}))
        if it.get("ok"):
            res = (it["data"].get("results") or [])
            # pick track result matching id or first song
            track_res = None
            for r in res:
                if r.get("wrapperType") == "track":
                    track_res = r; break
            if track_res:
                it["extracted"] = {
                    "trackId": track_res.get("trackId"), "trackName": track_res.get("trackName"),
                    "collectionName": track_res.get("collectionName"), "releaseDate": track_res.get("releaseDate"),
                    "primaryGenreName": track_res.get("primaryGenreName"),
                    "trackNumber": track_res.get("trackNumber"), "trackCount": track_res.get("trackCount"),
                    "discNumber": track_res.get("discNumber"), "discCount": track_res.get("discCount"),
                    "artworkUrl100": track_res.get("artworkUrl100"), "artworkUrl60": track_res.get("artworkUrl60"),
                    "collectionId": track_res.get("collectionId"), "artistName": track_res.get("artistName"),
                }
    entry["providers"]["itunes_raw"] = it

    # 4) Tidal track with album included
    ti = None
    td = o_entities.get("tidal")
    td_id = td.get("id") if td else None
    if not token:
        ti = {"ok": False, "skipped": True, "error": token_err}
    elif td_id:
        ti = tidal_get(f"https://openapi.tidal.com/v2/tracks/{td_id}?" + urllib.parse.urlencode({"countryCode":"US","include":"albums,artists"}), token)
        if ti.get("ok"):
            data = ti["data"]
            attrs = (data.get("data") or {}).get("attributes") or {}
            album_inc = None
            for inc in data.get("included") or []:
                if inc.get("type") == "albums":
                    album_inc = inc; break
            ti["extracted"] = {
                "track_id": (data.get("data") or {}).get("id"),
                "isrc": attrs.get("isrc"), "title": attrs.get("title"), "duration": attrs.get("duration"),
                "explicit": attrs.get("explicit"),
                "album": (album_inc or {}).get("attributes", {}).get("title"),
                "album_id": (album_inc or {}).get("id"),
                "album_type": (album_inc or {}).get("attributes", {}).get("albumType"),
                "release_date": (album_inc or {}).get("attributes", {}).get("releaseDate"),
                "barcodeId": (album_inc or {}).get("attributes", {}).get("barcodeId"),
            }
    else:
        ti = {"ok": False, "error": "no tidal id from odesli"}
    entry["providers"]["tidal_raw"] = ti

    # 5) MusicBrainz by each distinct ISRC
    isrcs = set()
    for k in ["deezer_raw","tidal_raw"]:
        p = entry["providers"].get(k)
        if not p or not p.get("ok"): continue
        ex = p.get("extracted") or {}
        if ex.get("isrc"): isrcs.add(ex.get("isrc"))
    # also odesli entities sometimes? not usually
    mb_results = {}
    for isrc in sorted(isrcs):
        time.sleep(1.1)  # MB rate limit
        mb_results[isrc] = mb_get(f"https://musicbrainz.org/ws/2/isrc/{urllib.parse.quote(isrc)}?" + urllib.parse.urlencode({"fmt":"json","inc":"releases+release-groups+artists"}))
    entry["providers"]["musicbrainz_by_isrc"] = mb_results

    results.append(entry)

out = {"results": results}
Path("scratch/odesli_probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
print("\nWrote scratch/odesli_probe.json", flush=True)

# summary table
print("\n## Odesli entity IDs per track")
for e in results:
    print(e["spotify_id"], json.dumps(e.get("odesli_entity_ids")))
