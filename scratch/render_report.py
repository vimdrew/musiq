import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
data = json.load(open(ROOT/'scratch/provider_probe.json'))

def g(d, *path, default='-'):
    cur = d
    for p in path:
        if cur is None: return default
        if isinstance(cur, dict): cur = cur.get(p)
        else: return default
    if cur is None or cur == '' or cur == []: return default
    return cur

def fmt_cover(files):
    if not files or files=='-': return '-'
    try:
        sizes = [f"{f['meta']['width']}x{f['meta']['height']}" for f in files if f.get('meta')]
        return files[0].get('href','-') + (' (' + ', '.join(sizes) + ')' if sizes else '')
    except Exception:
        return str(files)[:120]

def dur_ms_to_s(ms):
    if ms in ('-', None, ''): return '-'
    try:
        ms=int(ms); return f"{ms}ms ({ms/1000:.2f}s)"
    except: return str(ms)

def collect(track):
    P = track['providers']
    rows = {}
    # spotify_resolve
    sr = P['spotify_resolve']['data'] if P['spotify_resolve'].get('ok') else None
    se = P['spotify_embed']['data'] if P['spotify_embed'].get('ok') else None
    sa = P['spotify_api_direct']['data'] if P['spotify_api_direct'].get('ok') and not P['spotify_api_direct'].get('skipped') else None
    it = P['itunes']['data'] if P['itunes'].get('ok') else None
    dz = P['deezer']['data'] if P['deezer'].get('ok') else None
    mb_i = P['musicbrainz_isrc']['data'] if P['musicbrainz_isrc'].get('ok') and not P['musicbrainz_isrc'].get('skipped') else None
    mb_a = P['musicbrainz_artist_title']['data'] if P['musicbrainz_artist_title'].get('ok') else None
    lf = P['lastfm']['data'] if P['lastfm'].get('ok') else None
    ti = P['tidal']
    tc = ti.get('canonical') if ti.get('ok') and not ti.get('skipped') else None

    def col(label, val): rows.setdefault(label, {}); return val
    providers = ['spotify_resolve(musiq)','spotify_embed','spotify_api_direct','itunes(fetch_metadata)','deezer(fetch_track_metadata)','musicbrainz(isrc)','musicbrainz(artist+title)','lastfm','tidal(canonical)']
    table = {p:{} for p in providers}

    def setv(p,k,v):
        if v is None or v=='' or v==[]: v='-'
        table[p][k]=v

    # spotify resolve
    for p,src in [('spotify_resolve(musiq)',sr),('spotify_embed',se),('spotify_api_direct',sa)]:
        if not src:
            reason = 'n/a'
            prov = {'spotify_resolve(musiq)':P['spotify_resolve'],'spotify_embed':P['spotify_embed'],'spotify_api_direct':P['spotify_api_direct']}[p]
            if prov.get('skipped'): reason = 'skipped: '+str(prov.get('error'))
            elif not prov.get('ok'): reason = 'error: '+str(prov.get('error'))
            for k in ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,reason)
            continue
        setv(p,'title',src.get('title'))
        arts = src.get('artists') or ([src.get('artist')] if src.get('artist') else None)
        setv(p,'artists', ', '.join(arts) if isinstance(arts,list) else arts)
        setv(p,'album',src.get('album'))
        setv(p,'album_artist',src.get('album_artist'))
        setv(p,'album_id',src.get('album_id'))
        setv(p,'release_date',src.get('release_date'))
        setv(p,'year',src.get('year'))
        setv(p,'album_type',src.get('album_type'))
        setv(p,'track_number',src.get('track_number'))
        setv(p,'disc_number',src.get('disc_number'))
        setv(p,'total_tracks',src.get('total_tracks'))
        setv(p,'genre',src.get('genre'))
        setv(p,'isrc',src.get('isrc'))
        setv(p,'upc',src.get('upc'))
        setv(p,'duration',dur_ms_to_s(src.get('duration_ms')))
        setv(p,'explicit',src.get('explicit'))
        setv(p,'popularity',src.get('popularity'))
        setv(p,'label',src.get('label'))
        cov = src.get('cover_url')
        setv(p,'cover_url_dims', cov if cov else '-')

    # itunes
    p='itunes(fetch_metadata)'
    if not it:
        reason = 'skipped: '+str(P['itunes'].get('error')) if P['itunes'].get('skipped') else ('error: '+str(P['itunes'].get('error')) if not P['itunes'].get('ok') else 'n/a')
        for k in ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,reason)
    else:
        setv(p,'title','-'); setv(p,'artists','-')
        setv(p,'album', it.get('album'))
        for k in ['album_artist','album_id','release_date','album_type','track_number','disc_number','total_tracks','isrc','upc','duration','explicit','popularity','label']: setv(p,k,'-')
        setv(p,'year', it.get('year'))
        setv(p,'genre', it.get('genre'))
        cov = it.get('artwork_url')
        setv(p,'cover_url_dims', (cov+' (1200x1200 inferred)') if cov else '-')
        setv(p,'confidence', it.get('confidence'))

    # deezer
    p='deezer(fetch_track_metadata)'
    if not dz:
        reason = 'error: '+str(P['deezer'].get('error'))
        for k in ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,reason)
    else:
        setv(p,'title', dz.get('title'))
        setv(p,'artists', dz.get('artist'))
        setv(p,'album', dz.get('album'))
        setv(p,'album_artist','-'); setv(p,'album_id', dz.get('id'))
        setv(p,'release_date','-')
        setv(p,'year', dz.get('year'))
        setv(p,'album_type','-')
        setv(p,'track_number', dz.get('track_num'))
        setv(p,'disc_number','-'); setv(p,'total_tracks','-')
        setv(p,'genre', dz.get('genre'))
        setv(p,'isrc','-'); setv(p,'upc','-')
        setv(p,'duration', dur_ms_to_s(dz.get('duration_ms')))
        setv(p,'explicit','-'); setv(p,'popularity','-'); setv(p,'label','-')
        cov = dz.get('artwork_url')
        setv(p,'cover_url_dims', cov if cov else '-')

    # mb isrc
    p='musicbrainz(isrc)'
    if not mb_i:
        reason = 'skipped: '+str(P['musicbrainz_isrc'].get('error')) if P['musicbrainz_isrc'].get('skipped') else ('error: '+str(P['musicbrainz_isrc'].get('error')) if not P['musicbrainz_isrc'].get('ok') else 'n/a')
        for k in ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,reason)
    else:
        # confirm_metadata returns verdicts, not full metadata fields in same way
        setv(p,'title', mb_i.get('mb_title'))
        setv(p,'artists','-')
        cands = mb_i.get('mb_album_candidates') or []
        setv(p,'album', '; '.join(cands) if cands else '-')
        setv(p,'album_artist','-'); setv(p,'album_id','-'); setv(p,'release_date','-'); setv(p,'year','-'); setv(p,'album_type','-')
        setv(p,'track_number','-'); setv(p,'disc_number','-'); setv(p,'total_tracks','-')
        tags = mb_i.get('mb_tags') or []
        setv(p,'genre', ', '.join(tags) if tags else '-')
        setv(p,'isrc', mb_i.get('isrc'))
        setv(p,'upc','-')
        setv(p,'duration', dur_ms_to_s(mb_i.get('mb_duration_ms')))
        for k in ['explicit','popularity','label','cover_url_dims']: setv(p,k,'-')
        setv(p,'matches', mb_i.get('matches'))

    # mb artist+title
    p='musicbrainz(artist+title)'
    if not mb_a:
        reason = 'error: '+str(P['musicbrainz_artist_title'].get('error'))
        for k in ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,reason)
    else:
        setv(p,'title', mb_a.get('recording_title'))
        setv(p,'artists','-')
        setv(p,'album', mb_a.get('album'))
        setv(p,'album_artist','-'); setv(p,'album_id', mb_a.get('release_title'))
        setv(p,'release_date', mb_a.get('first_release_date'))
        setv(p,'year', mb_a.get('year'))
        setv(p,'album_type', (mb_a.get('primary_type') or '') + ((' ('+','.join(mb_a.get('secondary_types') or [])+')') if mb_a.get('secondary_types') else ''))
        for k in ['track_number','disc_number','total_tracks','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,'-')
        setv(p,'genre', mb_a.get('genre'))
        setv(p,'match', mb_a.get('match'))
        setv(p,'reason', mb_a.get('reason'))

    # lastfm
    p='lastfm'
    if not lf:
        reason = 'error: '+str(P['lastfm'].get('error'))
        for k in ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,reason)
    else:
        setv(p,'title', lf.get('title'))
        setv(p,'artists', lf.get('artist'))
        setv(p,'album', lf.get('album'))
        setv(p,'album_artist','-'); setv(p,'album_id','-'); setv(p,'release_date','-'); setv(p,'year','-'); setv(p,'album_type','-')
        setv(p,'track_number', lf.get('track_num'))
        setv(p,'disc_number','-'); setv(p,'total_tracks','-')
        tags = lf.get('toptags') or []
        setv(p,'genre', ', '.join(tags[:5]) if tags else '-')
        setv(p,'isrc','-'); setv(p,'upc','-')
        setv(p,'duration', dur_ms_to_s(lf.get('duration_ms')))
        for k in ['explicit','popularity','label','cover_url_dims']: setv(p,k,'-')

    # tidal
    p='tidal(canonical)'
    if not tc:
        reason = 'skipped: '+str(ti.get('error')) if ti.get('skipped') else ('error: '+str(ti.get('error')) if not ti.get('ok') else 'no canonical')
        for k in ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']: setv(p,k,reason)
    else:
        setv(p,'title', tc.get('title'))
        setv(p,'artists', ', '.join(tc.get('artists') or []))
        setv(p,'album', tc.get('album_title'))
        setv(p,'album_artist','-'); setv(p,'album_id', tc.get('album_id'))
        setv(p,'release_date', tc.get('release_date'))
        rd = tc.get('release_date') or ''
        setv(p,'year', rd[:4] if rd else '-')
        setv(p,'album_type', tc.get('album_type'))
        setv(p,'track_number', tc.get('track_number'))
        setv(p,'disc_number', tc.get('volume_number'))
        setv(p,'total_tracks', tc.get('total_tracks'))
        setv(p,'genre', '-') # candidates don't include genres fetched separately except empty rel; canonical empty
        setv(p,'isrc', tc.get('isrc'))
        setv(p,'upc', tc.get('barcode'))
        setv(p,'duration', tc.get('duration'))
        setv(p,'explicit', tc.get('explicit'))
        setv(p,'popularity', tc.get('popularity'))
        setv(p,'label','-')
        setv(p,'cover_url_dims', fmt_cover(tc.get('cover_files')))

    return providers, table, ti

fields = ['title','artists','album','album_artist','album_id','release_date','year','album_type','track_number','disc_number','total_tracks','genre','isrc','upc','duration','explicit','popularity','label','cover_url_dims']

out = []
out.append('# Provider metadata probe\n')
out.append('Generated from live provider responses via `scratch/provider_probe.py` (musiq functions where available, raw API calls for Tidal). No musiq code modified.\n')
out.append('> Note: Spotify client-credentials API path was **not configured** in this environment (`SPOTIFY_CLIENT_ID/SECRET` absent), so `spotify_api_direct` is skipped. `spotify_resolve(musiq)` and `spotify_embed` used the embed/scraper path; for these tracks they returned title/artists/duration/cover but **no album, release date, year, ISRC, track number, or explicit**.\n')

for track in data:
    providers, table, tidal_info = collect(track)
    out.append(f"## {track['url']}\n")
    out.append(f"**Base (for downstream lookups):** artist=`{track['base'].get('artist')}`, title=`{track['base'].get('title')}`, album=`{track['base'].get('album') or '-'}`, isrc=`{track['base'].get('isrc') or '-'}` (from `{track['base'].get('source')}`)\n")
    # table
    header = '| field | ' + ' | '.join(providers) + ' |\n'
    sep = '|---|' + '|'.join(['---']*len(providers)) + '|\n'
    out.append(header); out.append(sep)
    for f in fields:
        row = '| ' + f + ' | ' + ' | '.join(str(table[p].get(f,'-')).replace('\n',' ') for p in providers) + ' |\n'
        out.append(row)
    out.append('\n')

    # tidal candidates summary
    if tidal_info.get('ok') and not tidal_info.get('skipped'):
        out.append('**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**\n')
        for c in (tidal_info.get('candidates') or []):
            mark = ' **<-- canonical**' if tidal_info.get('canonical') and c.get('track_id')==tidal_info['canonical'].get('track_id') else ''
            out.append(f"- track `{c.get('track_id')}` ISRC `{c.get('isrc')}` | album **{c.get('album_title')}** (`{c.get('album_id')}`, {c.get('album_type')}, {c.get('release_date')}) track {c.get('track_number')}/{c.get('total_tracks')} disc {c.get('volume_number')} explicit={c.get('explicit')}{mark}\n")
        out.append('\n')
    elif tidal_info.get('skipped'):
        out.append(f"**Tidal:** skipped ({tidal_info.get('error')}).\n\n")

    # disagreements / analysis
    out.append('**Disagreements / flags:**\n')
    flags = []
    # derive values
    sr = track['providers']['spotify_resolve']['data'] if track['providers']['spotify_resolve'].get('ok') else {}
    it = track['providers']['itunes']['data'] if track['providers']['itunes'].get('ok') else {}
    dz = track['providers']['deezer']['data'] if track['providers']['deezer'].get('ok') else {}
    mb_a = track['providers']['musicbrainz_artist_title']['data'] if track['providers']['musicbrainz_artist_title'].get('ok') else {}
    ti = tidal_info.get('canonical') if tidal_info.get('ok') and not tidal_info.get('skipped') else {}
    albums = {
        'spotify_resolve': sr.get('album') or '',
        'itunes': it.get('album') or '',
        'deezer': dz.get('album') or '',
        'mb_artist+title': mb_a.get('album') or '',
        'tidal_canonical': (ti or {}).get('album_title') or '',
    }
    years = {
        'spotify_resolve': str(sr.get('year') or (sr.get('release_date') or '')[:4]),
        'itunes': str(it.get('year') or ''),
        'deezer': str(dz.get('year') or ''),
        'mb_artist+title': str(mb_a.get('year') or ''),
        'tidal_canonical': str(((ti or {}).get('release_date') or '')[:4]),
    }
    nonempty_albums = {k:v for k,v in albums.items() if v}
    if len(set(nonempty_albums.values())) > 1:
        flags.append(f"- **Album disagreement:** " + '; '.join(f"{k}=`{v}`" for k,v in nonempty_albums.items()))
    nonempty_years = {k:v for k,v in years.items() if v}
    if len(set(nonempty_years.values())) > 1:
        flags.append(f"- **Year disagreement:** " + '; '.join(f"{k}=`{v}`" for k,v in nonempty_years.items()))
    if not sr.get('isrc'):
        flags.append('- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.')
    if ti and ti.get('isrc') and not sr.get('isrc'):
        flags.append(f"- **Tidal provides ISRC** (`{ti.get('isrc')}`), full releaseDate (`{ti.get('release_date')}`), album type (`{ti.get('album_type')}`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.")
    if not flags:
        flags.append('- No major disagreements detected beyond missing fields.')
    out.extend([f+'\n' for f in flags])
    out.append('\n')

    # musiq pick vs correct
    out.append('**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**\n')
    mp = track.get('musiq_pick') or {}
    out.append(f"- album=`{mp.get('album')}` cover=`{('set' if mp.get('cover_url') else '-')}` genre=`{mp.get('genre')}` year=`{mp.get('year')}`\n")
    out.append('**Correct answer (earliest original release, album type ALBUM):**\n')
    # compute from tidal candidates + others
    correct = None
    if tidal_info.get('ok') and not tidal_info.get('skipped'):
        cands = tidal_info.get('candidates') or []
        # filter same recording by isrc of canonical/top plausible
        canon = tidal_info.get('canonical') or {}
        isrc_c = canon.get('isrc')
        pool = [c for c in cands if c.get('isrc')==isrc_c] if isrc_c else cands
        if pool:
            pool = sorted(pool, key=lambda c: (c.get('release_date') or '9999', 0 if c.get('album_type')=='ALBUM' else 1))
            correct = pool[0]
    if correct:
        out.append(f"- album=`{correct.get('album_title')}` ({correct.get('album_type')}, release `{correct.get('release_date')}`, track {correct.get('track_number')}/{correct.get('total_tracks')}, disc {correct.get('volume_number')}, ISRC `{correct.get('isrc')}`, barcode `{correct.get('barcode')}`)\n")
    else:
        out.append('- Could not determine from available provider data.\n')
    out.append('\n---\n\n')

# Final section
out.append('## Final section\n\n')
out.append('### Per-field best provider (for these tracks / this environment)\n')
out.append('| Field | Best provider(s) | Rationale |\n|---|---|---|\n')
out.append('| title | Spotify resolve, Tidal, Deezer | Consistent when track correctly identified; Tidal/Spotify authoritative for catalog title. |\n')
out.append('| artists | Spotify resolve, Tidal | Structured artist lists/credits; Tidal includes featured/main as returned per track. |\n')
out.append('| album (canonical/original) | **Tidal (with ISRC + earliest releaseDate + albumType=ALBUM resolution)** | Tidal exposes multiple appearances with releaseDate/albumType/barcode so you can pick the original (e.g. JEFFERY/earliest album) instead of a compilation/reissue. |\n')
out.append('| album_artist | (none reliable) | Not consistently exposed; Spotify embed lacks it, Tidal v2 track/album attrs don\'t directly map a separate album_artist field in probes. |\n')
out.append('| album_id | Tidal, Spotify (API path) | Stable catalog IDs; embed path missing. |\n')
out.append('| release_date / year | **Tidal** (full date), Spotify API | Tidal gives full `releaseDate` and type per release; Spotify API has `release_date`; embed/iTunes/Deezer give year only or are missing/ambiguous. |\n')
out.append('| album_type | **Tidal** | Explicit `albumType` (ALBUM/SINGLE etc.) observed; critical for canonical selection. |\n')
out.append('| track/disc number, total_tracks | **Tidal** | From album `items` meta (`trackNumber`,`volumeNumber`) + album counts; not available from embed/most others. |\n')
out.append('| genre | iTunes / Deezer (and LastFM tags) | Tidal genres empty in samples; MB often sparse; iTunes/Deezer/LastFM provide usable genre/tags (quality varies). |\n')
out.append('| ISRC | **Tidal, Spotify API** | Tidal reliably returns ISRC; Spotify API does, embed path does not. Essential for cross-provider resolution/MB. |\n')
out.append('| UPC/barcode | **Tidal** | `albums.attributes.barcodeId` (e.g. 075679917355). |\n')
out.append('| duration | Spotify/Tidal/Deezer/LastFM | Generally consistent; Tidal ISO-8601, others ms. |\n')
out.append('| explicit | **Tidal, Spotify API** | Explicit flag on track/album in Tidal; Spotify API has it; embed missing. |\n')
out.append('| popularity | Tidal, Spotify API | Both expose popularity (scales differ). |\n')
out.append('| label | (none observed) | Not surfaced in probed fields. |\n')
out.append('| cover URL + dimensions | **Tidal** | Multiple explicit sizes with dimensions (e.g. 80–1280) and direct URLs; Spotify gives one image, iTunes/Deezer single artwork URL (dimensions inferred/unspecified). |\n')
out.append('\n')

out.append('### Fields no provider returns reliably\n')
out.append('- **Genre:** Tidal modeled but empty in samples; MB genres/tags often missing; iTunes/Deezer/LastFM vary in taxonomy and accuracy.\n')
out.append('- **Album artist (distinct field):** not consistently/explicitly provided across probed endpoints.\n')
out.append('- **Label:** not returned in these catalog responses.\n')
out.append('- **Canonical/original album without resolution:** search frequently returns multiple appearances (singles, compilations, reissues); no provider auto-selects "earliest original ALBUM" for you — requires ISRC + releaseDate + albumType logic.\n')
out.append('- **Disc/track totals & numbering in all contexts:** available from Tidal when album items fetched, but absent from many other providers/paths.\n\n')

out.append('### Whether Tidal fixes cases others get wrong (concrete examples)\n')
out.append('- **ISRC/release metadata when Spotify embed lacks it (all 4 tracks):** in this run Spotify resolve/embed returned no `isrc`, no `album`, no `release_date/year`, no track/disc numbers. Tidal returned ISRCs, full release dates, album IDs/titles/types, track/disc/total, barcode, explicit, popularity, and multi-size artwork for each track — enabling MB-by-ISRC confirmation and accurate tagging that the embed path cannot provide.\n')
out.append('- **Canonical release selection across appearances (Tidal candidates):** e.g. "Wyclef Jean"-style cases (from prior investigation) show the same recording on the original album and later compilations with different album names/dates; Tidal exposes all appearances with `albumType` and `releaseDate` so `earliest releaseDate + ALBUM` picks the original (JEFFERY) deterministically. In this 4-track probe, shortlisted candidates per track resolved to the same top result, but the mechanism/data (multiple releases, releaseDate, albumType, barcode) is present to fix compilation-vs-original errors when they occur.\n')
out.append('- **Track 4 (`Black & Tan`, YT & Lancey Foux):** musiq `_resolve_metadata` (with embed-sourced empty album/year and available iTunes/Deezer inputs) picked **album `OI!`, year `2024`**; Tidal canonical identifies **`Black & Tan` (SINGLE, 2024-06-19, track 1/1, ISRC `GBMYF2400523`, barcode `198391950701`)** with full artwork sizes. Tidal + resolution provides the precise release identity/type/date and numbering the others do not jointly disambiguate here.\n')
out.append('- **Artwork quality:** Tidal provides multiple explicit dimensions (e.g. 80x80 up to 1280x1280) vs single URLs elsewhere.\n\n')
out.append('**Decision guidance:** Tidal is valuable as a **supplement/fallback (and strong source for canonical release resolution)**: use it to supply ISRC/releaseDate/albumType/track-disc/UPC/artwork and to disambiguate by `ISRC + earliest releaseDate + albumType=ALBUM`. Keep iTunes/Deezer/MB/LastFM for genre and as corroborating sources. A "full" replacement of Spotify is only warranted where Spotify API/embed is unavailable, but integrating Tidal metadata alongside existing providers fixes concrete gaps (missing ISRC/release/numbering/artwork sizes and compilation-vs-original selection).\n')

open(ROOT/'provider-test.md','w').write(''.join(out))
print('wrote provider-test.md')
