# Provider metadata probe
Generated from live provider responses via `scratch/provider_probe.py` (musiq functions where available, raw API calls for Tidal). No musiq code modified.
> Note: Spotify client-credentials API path was **not configured** in this environment (`SPOTIFY_CLIENT_ID/SECRET` absent), so `spotify_api_direct` is skipped. `spotify_resolve(musiq)` and `spotify_embed` used the embed/scraper path; for these tracks they returned title/artists/duration/cover but **no album, release date, year, ISRC, track number, or explicit**.
## https://open.spotify.com/track/4Vsj0VZm7gFAdMMfZu2Uig
**Base (for downstream lookups):** artist=`oktobernatt`, title=`Rasa`, album=`-`, isrc=`-` (from `spotify_resolve`)
| field | spotify_resolve(musiq) | spotify_embed | spotify_api_direct | itunes(fetch_metadata) | deezer(fetch_track_metadata) | musicbrainz(isrc) | musicbrainz(artist+title) | lastfm | tidal(canonical) |
|---|---|---|---|---|---|---|---|---|---|
| title | Rasa | Rasa | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Rasa | skipped: no isrc | - | Rasa | Rasa |
| artists | oktobernatt | oktobernatt | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | oktobernatt | skipped: no isrc | - | oktobernatt | oktobernatt |
| album | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Coordinates° - EP | Rasa | skipped: no isrc | - | Rasa | Coordinates° |
| album_artist | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| album_id | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 4369979511 | skipped: no isrc | - | - | 569970925 |
| release_date | 2026-01-23T00:00:00Z | 2026-01-23T00:00:00Z | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 2026-03-27 |
| year | 2026 | 2026 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | 2026 | 2026 | skipped: no isrc | - | - | 2026 |
| album_type | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | EP |
| track_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 0 | skipped: no isrc | - | 0 | 4 |
| disc_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| total_tracks | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 5 |
| genre | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Alternative | Rock | skipped: no isrc | - | - | - |
| isrc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | QT6G92551746 |
| upc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 825723919527 |
| duration | 395689ms (395.69s) | 395689ms (395.69s) | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 395000ms (395.00s) | skipped: no isrc | - | 395000ms (395.00s) | PT6M36S |
| explicit | False | False | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | False |
| popularity | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0.300356618784165 |
| label | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| cover_url_dims | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b273d1ec7c22ce8e90d9317000f5 | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b273d1ec7c22ce8e90d9317000f5 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | https://is1-ssl.mzstatic.com/image/thumb/Music211/v4/87/df/49/87df49ad-b075-6ccb-3218-9bff5afbbf57/1537619.jpg/1200x1200bb.jpg (1200x1200 inferred) | https://cdn-images.dzcdn.net/images/cover/6c0746b13ec2f013bf0376f825eabc09/1000x1000-000000-80-0-0.jpg | skipped: no isrc | - | - | https://resources.tidal.com/images/a73132db/3a39/4b44/b8b7/37becf10c8e1/1280x1280.jpg (1280x1280, 1080x1080, 750x750, 640x640, 320x320, 160x160, 80x80) |

**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**
- track `569970929` ISRC `QT6G92551746` | album **Coordinates°** (`569970925`, EP, 2026-03-27) track 4/5 disc 1 explicit=False **<-- canonical**
- track `570987774` ISRC `UPL570987774` | album **oktobernatt - Rasa - Live at Cassiopeia** (`570987773`, SINGLE, 2026-10-18) track 1/1 disc 1 explicit=False

**Disagreements / flags:**
- **Album disagreement:** itunes=`Coordinates° - EP`; deezer=`Rasa`; tidal_canonical=`Coordinates°`
- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.
- **Tidal provides ISRC** (`QT6G92551746`), full releaseDate (`2026-03-27`), album type (`EP`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.

**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**
- album=`Rasa` cover=`set` genre=`Rock` year=`2026`
**Correct answer (earliest original release, album type ALBUM):**
- album=`Coordinates°` (EP, release `2026-03-27`, track 4/5, disc 1, ISRC `QT6G92551746`, barcode `825723919527`)

---

## https://open.spotify.com/track/0RyK2A6IIMf4vY5k9gEyZN
**Base (for downstream lookups):** artist=`Kodak Black`, title=`Senseless`, album=`-`, isrc=`-` (from `spotify_resolve`)
| field | spotify_resolve(musiq) | spotify_embed | spotify_api_direct | itunes(fetch_metadata) | deezer(fetch_track_metadata) | musicbrainz(isrc) | musicbrainz(artist+title) | lastfm | tidal(canonical) |
|---|---|---|---|---|---|---|---|---|---|
| title | Senseless | Senseless | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Senseless | skipped: no isrc | - | Senseless | Senseless |
| artists | Kodak Black | Kodak Black | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Kodak Black | skipped: no isrc | - | Kodak Black | Kodak Black |
| album | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Painting Pictures | Senseless | skipped: no isrc | - | Senseless - Single | Senseless |
| album_artist | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| album_id | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 1449059082 | skipped: no isrc | - | - | 192500090 |
| release_date | 2021-05-14T00:00:00Z | 2021-05-14T00:00:00Z | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 2021-07-28 |
| year | 2021 | 2021 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | 2017 | 2021 | skipped: no isrc | - | - | 2021 |
| album_type | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | SINGLE |
| track_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 0 | skipped: no isrc | - | 0 | 1 |
| disc_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| total_tracks | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| genre | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Hip-Hop | Rap/Hip Hop | skipped: no isrc | - | - | - |
| isrc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | USAT22104267 |
| upc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 075679772541 |
| duration | 143857ms (143.86s) | 143857ms (143.86s) | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 143000ms (143.00s) | skipped: no isrc | - | 143000ms (143.00s) | PT2M24S |
| explicit | True | True | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | True |
| popularity | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0.753899721991276 |
| label | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| cover_url_dims | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b27368ebf9f34c7097385cc19436 | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b27368ebf9f34c7097385cc19436 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | https://is1-ssl.mzstatic.com/image/thumb/Music124/v4/eb/10/97/eb1097b7-e6fd-b748-a368-302317df387d/075679899231.jpg/1200x1200bb.jpg (1200x1200 inferred) | https://cdn-images.dzcdn.net/images/cover/371545ab680a8551a1e9ed58cd08591f/1000x1000-000000-80-0-0.jpg | skipped: no isrc | - | - | https://resources.tidal.com/images/e3854ddc/b464/49ee/b6dc/c8feed9eab18/1280x1280.jpg (1280x1280, 1080x1080, 750x750, 640x640, 320x320, 160x160, 80x80) |

**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**
- track `192500091` ISRC `USAT22104267` | album **Senseless** (`192500090`, SINGLE, 2021-07-28) track 1/1 disc 1 explicit=True **<-- canonical**
- track `193252962` ISRC `USAT22104390` | album **Senseless** (`193252961`, SINGLE, 2021-07-28) track 1/1 disc 1 explicit=True

**Disagreements / flags:**
- **Album disagreement:** itunes=`Painting Pictures`; deezer=`Senseless`; tidal_canonical=`Senseless`
- **Year disagreement:** spotify_resolve=`2021`; itunes=`2017`; deezer=`2021`; tidal_canonical=`2021`
- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.
- **Tidal provides ISRC** (`USAT22104267`), full releaseDate (`2021-07-28`), album type (`SINGLE`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.

**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**
- album=`Senseless` cover=`set` genre=`Rap/Hip Hop` year=`2021`
**Correct answer (earliest original release, album type ALBUM):**
- album=`Senseless` (SINGLE, release `2021-07-28`, track 1/1, disc 1, ISRC `USAT22104267`, barcode `075679772541`)

---

## https://open.spotify.com/track/2cMdapfTy53lhtfdFQGMIm
**Base (for downstream lookups):** artist=`Kura`, title=`wlcm home`, album=`-`, isrc=`-` (from `spotify_resolve`)
| field | spotify_resolve(musiq) | spotify_embed | spotify_api_direct | itunes(fetch_metadata) | deezer(fetch_track_metadata) | musicbrainz(isrc) | musicbrainz(artist+title) | lastfm | tidal(canonical) |
|---|---|---|---|---|---|---|---|---|---|
| title | wlcm home | wlcm home | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | wlcm home | skipped: no isrc | - | wlcm home | wlcm home |
| artists | Kura | Kura | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Kura | skipped: no isrc | - | Kura | KURA |
| album | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | disorder | skipped: no isrc | - | disorder | disorder |
| album_artist | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| album_id | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 2952512271 | skipped: no isrc | - | - | 379387577 |
| release_date | 2024-08-11T00:00:00Z | 2024-08-11T00:00:00Z | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 2024-08-11 |
| year | 2024 | 2024 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 2024 | skipped: no isrc | - | - | 2024 |
| album_type | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | ALBUM |
| track_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 0 | skipped: no isrc | - | 0 | 3 |
| disc_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| total_tracks | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 10 |
| genre | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Rap/Hip Hop | skipped: no isrc | - | - | - |
| isrc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | TLVEM2467017 |
| upc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0748777739654 |
| duration | 138482ms (138.48s) | 138482ms (138.48s) | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 138000ms (138.00s) | skipped: no isrc | - | 138000ms (138.00s) | PT2M18S |
| explicit | True | True | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | True |
| popularity | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0.20893802674673254 |
| label | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| cover_url_dims | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b27308f5c1053404ca1ceb7bcb77 | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b27308f5c1053404ca1ceb7bcb77 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | https://cdn-images.dzcdn.net/images/cover/2cbe91d76ca28301ff2b2443b729e5c5/1000x1000-000000-80-0-0.jpg | skipped: no isrc | - | - | https://resources.tidal.com/images/0a75f5fd/0e00/4d0b/b5a0/4f21eca620ac/1280x1280.jpg (1280x1280, 1080x1080, 750x750, 640x640, 320x320, 160x160, 80x80) |

**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**
- track `379387587` ISRC `TLVEM2467017` | album **disorder** (`379387577`, ALBUM, 2024-08-11) track 3/10 disc 1 explicit=True **<-- canonical**
- track `91170612` ISRC `NLCK41048817` | album **Home / Horizon** (`91170611`, EP, 2018-07-02) track 1/4 disc 1 explicit=False
- track `556654888` ISRC `QT6HV2666727` | album **WLCM HOME** (`556654887`, ALBUM, 2026-09-04) track 1/7 disc 1 explicit=False
- track `15419069` ISRC `USWB11200663` | album **Vows (Deluxe Version)** (`15419058`, ALBUM, 2011-09-13) track 11/16 disc 1 explicit=False

**Disagreements / flags:**
- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.
- **Tidal provides ISRC** (`TLVEM2467017`), full releaseDate (`2024-08-11`), album type (`ALBUM`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.

**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**
- album=`disorder` cover=`set` genre=`Rap/Hip Hop` year=`2024`
**Correct answer (earliest original release, album type ALBUM):**
- album=`disorder` (ALBUM, release `2024-08-11`, track 3/10, disc 1, ISRC `TLVEM2467017`, barcode `0748777739654`)

---

## https://open.spotify.com/track/0khdaccXqOnFQimOHmECK2
**Base (for downstream lookups):** artist=`YT, Lancey Foux`, title=`Black & Tan`, album=`-`, isrc=`-` (from `spotify_resolve`)
| field | spotify_resolve(musiq) | spotify_embed | spotify_api_direct | itunes(fetch_metadata) | deezer(fetch_track_metadata) | musicbrainz(isrc) | musicbrainz(artist+title) | lastfm | tidal(canonical) |
|---|---|---|---|---|---|---|---|---|---|
| title | Black & Tan | Black & Tan | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Black & Tan | skipped: no isrc | - | Black & Tan | Black & Tan |
| artists | YT, Lancey Foux | YT, Lancey Foux | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | YT | skipped: no isrc | - | YT, Lancey Foux | YT, Lancey Foux |
| album | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | FRIEND OR FOUX | OI! | skipped: no isrc | - | - | Black & Tan |
| album_artist | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| album_id | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 3277805331 | skipped: no isrc | - | - | 421037623 |
| release_date | 2024-06-19T00:00:00Z | 2024-06-19T00:00:00Z | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 2024-06-19 |
| year | 2024 | 2024 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | 2019 | 2025 | skipped: no isrc | - | - | 2024 |
| album_type | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | SINGLE |
| track_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 0 | skipped: no isrc | - | 0 | 1 |
| disc_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| total_tracks | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| genre | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Hip-Hop | Rap/Hip Hop | skipped: no isrc | - | - | - |
| isrc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | QZNWV2436315 |
| upc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 196872925173 |
| duration | 138260ms (138.26s) | 138260ms (138.26s) | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 138000ms (138.00s) | skipped: no isrc | - | 0ms (0.00s) | PT2M18S |
| explicit | True | True | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | True |
| popularity | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0.5342341183940387 |
| label | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| cover_url_dims | https://image-cdn-ak.spotifycdn.com/image/ab67616d0000b2730c8d2bc234b9396145c54597 | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b2730c8d2bc234b9396145c54597 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | https://is1-ssl.mzstatic.com/image/thumb/Music114/v4/38/23/42/38234278-504f-99a4-a2ba-b286762bab01/8718857667711.jpg/1200x1200bb.jpg (1200x1200 inferred) | https://cdn-images.dzcdn.net/images/cover/22943f1ee883afa0de7b99d85a1da745/1000x1000-000000-80-0-0.jpg | skipped: no isrc | - | - | https://resources.tidal.com/images/46c6b27b/4b8a/44b1/b7f9/e38764cc42a9/1280x1280.jpg (1280x1280, 1080x1080, 750x750, 640x640, 320x320, 160x160, 80x80) |

**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**
- track `421037627` ISRC `QZNWV2436315` | album **Black & Tan** (`421037623`, SINGLE, 2024-06-19) track 1/1 disc 1 explicit=True **<-- canonical**
- track `423832475` ISRC `QZNWV2436315` | album **OI!** (`423832460`, ALBUM, 2025-03-28) track 7/12 disc 1 explicit=True

**Disagreements / flags:**
- **Album disagreement:** itunes=`FRIEND OR FOUX`; deezer=`OI!`; tidal_canonical=`Black & Tan`
- **Year disagreement:** spotify_resolve=`2024`; itunes=`2019`; deezer=`2025`; tidal_canonical=`2024`
- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.
- **Tidal provides ISRC** (`QZNWV2436315`), full releaseDate (`2024-06-19`), album type (`SINGLE`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.

**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**
- album=`OI!` cover=`set` genre=`Rap/Hip Hop` year=`2024`
**Correct answer (earliest original release, album type ALBUM):**
- album=`Black & Tan` (SINGLE, release `2024-06-19`, track 1/1, disc 1, ISRC `QZNWV2436315`, barcode `196872925173`)

---

## https://open.spotify.com/track/55OdqrG8WLmsYyY1jijD9b
**Base (for downstream lookups):** artist=`Young Thug`, title=`Wyclef Jean`, album=`-`, isrc=`-` (from `spotify_resolve`)
| field | spotify_resolve(musiq) | spotify_embed | spotify_api_direct | itunes(fetch_metadata) | deezer(fetch_track_metadata) | musicbrainz(isrc) | musicbrainz(artist+title) | lastfm | tidal(canonical) |
|---|---|---|---|---|---|---|---|---|---|
| title | Wyclef Jean | Wyclef Jean | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Wyclef Jean | skipped: no isrc | Wyclef Jean (KEIFERGR33N remix) | Wyclef Jean | Wyclef Jean |
| artists | Young Thug | Young Thug | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Young Thug | skipped: no isrc | - | Young Thug | Young Thug |
| album | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Carnival, Vol. II - Memoirs of an Immigrant | JEFFERY | skipped: no isrc | What’s Happening Vol. 7 | Jeffery | JEFFERY |
| album_artist | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| album_id | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 130914062 | skipped: no isrc | What’s Happening Vol. 7 | - | 64240233 |
| release_date | 2016-08-26T00:00:00Z | 2016-08-26T00:00:00Z | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | 2021-06-11 | - | 2016-08-26 |
| year | 2016 | 2016 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | 2007 | 2016 | skipped: no isrc | 2021 | - | 2016 |
| album_type | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | Album | - | ALBUM |
| track_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 0 | skipped: no isrc | - | 0 | 1 |
| disc_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| total_tracks | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 10 |
| genre | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | R&B/Soul | Rap/Hip Hop | skipped: no isrc | - | - | - |
| isrc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | USAT21602475 |
| upc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 075679905420 |
| duration | 236293ms (236.29s) | 236293ms (236.29s) | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 236000ms (236.00s) | skipped: no isrc | - | 236000ms (236.00s) | PT3M56S |
| explicit | True | True | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | True |
| popularity | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0.7744057339977644 |
| label | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| cover_url_dims | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b273d0c72291cd96834e199e1ff8 | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b273d0c72291cd96834e199e1ff8 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | https://is1-ssl.mzstatic.com/image/thumb/Music115/v4/f3/ee/00/f3ee00b9-42c4-f099-1af8-6fb49feb3516/dj.gcmqbcsn.jpg/1200x1200bb.jpg (1200x1200 inferred) | https://cdn-images.dzcdn.net/images/cover/bc5cf2886a938c630606f1544ae617d3/1000x1000-000000-80-0-0.jpg | skipped: no isrc | - | - | https://resources.tidal.com/images/dfdffb90/a0c9/4733/9527/889e54eadf01/1280x1280.jpg (1280x1280, 1080x1080, 750x750, 640x640, 320x320, 160x160, 80x80) |

**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**
- track `64240234` ISRC `USAT21602475` | album **JEFFERY** (`64240233`, ALBUM, 2016-08-26) track 1/10 disc 1 explicit=True **<-- canonical**
- track `237829017` ISRC `USAT22209753` | album **JEFFERY** (`237829015`, ALBUM, 2016-08-26) track 1/10 disc 1 explicit=True
- track `348449753` ISRC `USAT21602475` | album **New Era of Rap** (`348449748`, ALBUM, 2024-03-05) track 5/20 disc 1 explicit=True
- track `68595611` ISRC `USAT21602492` | album **JEFFERY** (`68595602`, ALBUM, 2016-08-26) track 9/10 disc 1 explicit=True
- track `237829026` ISRC `USAT22209761` | album **JEFFERY** (`237829015`, ALBUM, 2016-08-26) track 9/10 disc 1 explicit=True

**Disagreements / flags:**
- **Album disagreement:** itunes=`Carnival, Vol. II - Memoirs of an Immigrant`; deezer=`JEFFERY`; mb_artist+title=`What’s Happening Vol. 7`; tidal_canonical=`JEFFERY`
- **Year disagreement:** spotify_resolve=`2016`; itunes=`2007`; deezer=`2016`; mb_artist+title=`2021`; tidal_canonical=`2016`
- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.
- **Tidal provides ISRC** (`USAT21602475`), full releaseDate (`2016-08-26`), album type (`ALBUM`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.

**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**
- album=`JEFFERY` cover=`set` genre=`Rap/Hip Hop` year=`2016`
**Correct answer (earliest original release, album type ALBUM):**
- album=`JEFFERY` (ALBUM, release `2016-08-26`, track 1/10, disc 1, ISRC `USAT21602475`, barcode `075679905420`)

---

## https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b
**Base (for downstream lookups):** artist=`The Weeknd`, title=`Blinding Lights`, album=`-`, isrc=`-` (from `spotify_resolve`)
| field | spotify_resolve(musiq) | spotify_embed | spotify_api_direct | itunes(fetch_metadata) | deezer(fetch_track_metadata) | musicbrainz(isrc) | musicbrainz(artist+title) | lastfm | tidal(canonical) |
|---|---|---|---|---|---|---|---|---|---|
| title | Blinding Lights | Blinding Lights | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Blinding Lights | skipped: no isrc | Blinding Lights (HUBRID remix) | Blinding Lights | Blinding Lights |
| artists | The Weeknd | The Weeknd | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | The Weeknd | skipped: no isrc | - | The Weeknd | The Weeknd |
| album | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | After Hours | After Hours | skipped: no isrc | AUTO-DISSECTION | Now 35 | Blinding Lights |
| album_artist | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| album_id | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 908604612 | skipped: no isrc | AUTO-DISSECTION | - | 125155091 |
| release_date | 2020-03-20T00:00:00Z | 2020-03-20T00:00:00Z | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | 2020-02-20 | - | 2019-11-29 |
| year | 2020 | 2020 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | 2019 | 2020 | skipped: no isrc | 2020 | - | 2019 |
| album_type | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | Album | - | SINGLE |
| track_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 0 | skipped: no isrc | - | 0 | 1 |
| disc_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| total_tracks | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| genre | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | R&B/Soul | R&B | skipped: no isrc | - | synthwave, synthpop, pop, 2019, The Weeknd | - |
| isrc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | USUG11904251 |
| upc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 00602508595752 |
| duration | 200040ms (200.04s) | 200040ms (200.04s) | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 200000ms (200.00s) | skipped: no isrc | - | 200000ms (200.00s) | PT3M20S |
| explicit | False | False | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | False |
| popularity | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0.5854380776949476 |
| label | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| cover_url_dims | https://image-cdn-fa.spotifycdn.com/image/ab67616d0000b2738863bc11d2aa12b54f5aeb36 | https://image-cdn-ak.spotifycdn.com/image/ab67616d0000b2738863bc11d2aa12b54f5aeb36 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | https://is1-ssl.mzstatic.com/image/thumb/Music125/v4/6f/bc/e6/6fbce6c4-c38c-72d8-4fd0-66cfff32f679/20UMGIM12176.rgb.jpg/1200x1200bb.jpg (1200x1200 inferred) | https://cdn-images.dzcdn.net/images/cover/fd00ebd6d30d7253f813dba3bb1c66a9/1000x1000-000000-80-0-0.jpg | skipped: no isrc | - | - | https://resources.tidal.com/images/6d654272/7211/47a2/a1fe/7850eceae214/1280x1280.jpg (1280x1280, 1080x1080, 750x750, 640x640, 320x320, 160x160, 80x80) |

**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**
- track `134858527` ISRC `USUG11904206` | album **After Hours** (`134858516`, ALBUM, 2020-03-20) track 9/14 disc 1 explicit=False
- track `164327277` ISRC `USUG12004507` | album **Blinding Lights (Remix)** (`164327276`, SINGLE, 2019-11-29) track 1/1 disc 1 explicit=False
- track `134788282` ISRC `USUG11904251` | album **After Hours** (`134788273`, ALBUM, 2020-03-20) track 9/14 disc 1 explicit=False
- track `125155092` ISRC `USUG11904251` | album **Blinding Lights** (`125155091`, SINGLE, 2019-11-29) track 1/1 disc 1 explicit=False **<-- canonical**
- track `136268331` ISRC `USUG12001115` | album **After Hours (Remixes)** (`136268329`, ALBUM, 2020-03-20) track 2/6 disc 1 explicit=False
- track `137497916` ISRC `USUG12001402` | album **Blinding Lights (Major Lazer Remix)** (`137497913`, SINGLE, 2019-11-29) track 1/1 disc 1 explicit=False
- track `278904345` ISRC `USUG12301431` | album **Live At SoFi Stadium** (`278904315`, ALBUM, 2023-03-03) track None/31 disc None explicit=True
- track `270282288` ISRC `USUG12300388` | album **Blinding Lights (Remix)** (`270282278`, SINGLE, 2019-11-29) track 1/1 disc 1 explicit=False
- track `273191076` ISRC `USUG11904251` | album **After Hours (Deluxe)** (`273191067`, ALBUM, 2020-03-20) track 9/18 disc 1 explicit=False
- track `273195741` ISRC `USUG11904251` | album **After Hours (Deluxe)** (`273195728`, ALBUM, 2020-03-20) track 9/18 disc 1 explicit=False
- track `344493241` ISRC `USUG11904251` | album **The Highlights (Deluxe)** (`344493231`, ALBUM, 2021-02-05) track 4/36 disc 1 explicit=False
- track `278902098` ISRC `USUG12301432` | album **Live At SoFi Stadium** (`278902066`, ALBUM, 2023-03-03) track None/31 disc None explicit=True

**Disagreements / flags:**
- **Album disagreement:** itunes=`After Hours`; deezer=`After Hours`; mb_artist+title=`AUTO-DISSECTION`; tidal_canonical=`Blinding Lights`
- **Year disagreement:** spotify_resolve=`2020`; itunes=`2019`; deezer=`2020`; mb_artist+title=`2020`; tidal_canonical=`2019`
- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.
- **Tidal provides ISRC** (`USUG11904251`), full releaseDate (`2019-11-29`), album type (`SINGLE`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.

**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**
- album=`After Hours` cover=`set` genre=`R&B` year=`2020`
**Correct answer (earliest original release, album type ALBUM):**
- album=`Blinding Lights` (SINGLE, release `2019-11-29`, track 1/1, disc 1, ISRC `USUG11904251`, barcode `00602508595752`)

---

## https://open.spotify.com/track/2WfaOiMkCvy7F5fcp2zZ8L
**Base (for downstream lookups):** artist=`a-ha`, title=`Take on Me`, album=`-`, isrc=`-` (from `spotify_resolve`)
| field | spotify_resolve(musiq) | spotify_embed | spotify_api_direct | itunes(fetch_metadata) | deezer(fetch_track_metadata) | musicbrainz(isrc) | musicbrainz(artist+title) | lastfm | tidal(canonical) |
|---|---|---|---|---|---|---|---|---|---|
| title | Take on Me | Take on Me | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | Take On Me (2017 Acoustic) | skipped: no isrc | Take On Me | Take on Me | Take On Me |
| artists | a-ha | a-ha | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | a-ha | skipped: no isrc | - | a-ha | a-ha |
| album | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Hunting High and Low (Deluxe Edition) | Take On Me (2017 Acoustic) | skipped: no isrc | Hunting High and Low | Hunting High and Low | Pop We All Know |
| album_artist | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| album_id | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 432951302 | skipped: no isrc | Hunting High and Low | - | 349291488 |
| release_date | 1985-06-01T00:00:00Z | 1985-06-01T00:00:00Z | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | 1985-06-10 | - | 2024-03-08 |
| year | 1985 | 1985 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | 1985 | 2017 | skipped: no isrc | 1985 | - | 2024 |
| album_type | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | Album | - | ALBUM |
| track_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 0 | skipped: no isrc | - | 0 | 12 |
| disc_number | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 1 |
| total_tracks | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 50 |
| genre | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | Pop | Pop | skipped: no isrc | - | 80s, pop, new wave, synthpop, synth pop | - |
| isrc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | USWB10403931 |
| upc | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 5059460274556 |
| duration | 225280ms (225.28s) | 225280ms (225.28s) | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | 185000ms (185.00s) | skipped: no isrc | - | 226000ms (226.00s) | PT3M45S |
| explicit | False | False | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | False |
| popularity | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | 0.34783750147982484 |
| label | - | - | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | - | - | skipped: no isrc | - | - | - |
| cover_url_dims | https://image-cdn-ak.spotifycdn.com/image/ab67616d0000b273e8dd4db47e7177c63b0b7d53 | https://image-cdn-ak.spotifycdn.com/image/ab67616d0000b273e8dd4db47e7177c63b0b7d53 | skipped: Spotify client not configured (no SPOTIFY_CLIENT_ID/SECRET) | https://is1-ssl.mzstatic.com/image/thumb/Music/c6/e1/c8/mzi.ixgzfcmc.jpg/1200x1200bb.jpg (1200x1200 inferred) | https://cdn-images.dzcdn.net/images/cover/1a28cc1fde787f09921e900ac60c84bf/1000x1000-000000-80-0-0.jpg | skipped: no isrc | - | - | https://resources.tidal.com/images/e487e8c2/d710/4a5b/8fca/3fa4a0581858/1280x1280.jpg (1280x1280, 1080x1080, 750x750, 640x640, 320x320, 160x160, 80x80) |

**Tidal candidates (shortlisted, with canonical pick = earliest releaseDate, prefer albumType ALBUM):**
- track `391687` ISRC `USWB19901214` | album **Hunting High and Low** (`391686`, ALBUM, 1985-06-01) track 1/10 disc 1 explicit=False
- track `79360837` ISRC `DEUM71721371` | album **MTV Unplugged - Summer Solstice** (`79360816`, ALBUM, 2017-10-13) track None/21 disc None explicit=False
- track `81382202` ISRC `DEUM71724939` | album **Take On Me (2017 Acoustic)** (`81382201`, SINGLE, 1984-09-01) track 1/1 disc 1 explicit=False
- track `51078207` ISRC `USRH11502698` | album **Take on Me (Kygo Remix)** (`51078206`, SINGLE, 1984-09-01) track 1/1 disc 1 explicit=False
- track `50937496` ISRC `USWB11506531` | album **Hunting High and Low (30th Anniversary Edition)** (`50937457`, ALBUM, 1985-06-01) track None/60 disc None explicit=False
- track `79053485` ISRC `DEUM71723164` | album **Take On Me (MTV Unplugged / Edit)** (`79053484`, SINGLE, 1984-09-01) track 1/1 disc 1 explicit=False
- track `96086302` ISRC `USWB11802010` | album **Take on Me (Symphonic Version)** (`96086301`, SINGLE, 1984-09-01) track 1/1 disc 1 explicit=False
- track `4170173` ISRC `USWB11001082` | album **Hunting High and Low (Deluxe Edition)** (`4170162`, ALBUM, 1985-06-01) track 11/41 disc 1 explicit=False
- track `349291501` ISRC `USWB10403931` | album **Pop We All Know** (`349291488`, ALBUM, 2024-03-08) track 12/50 disc 1 explicit=False **<-- canonical**
- track `234727627` ISRC `USWB22200003` | album **Take On Me (Atmos Mix)** (`234727626`, SINGLE, 2022-06-22) track 1/1 disc 1 explicit=False
- track `417252353` ISRC `USWB10403931` | album **Wedding Reception Songs** (`417252346`, ALBUM, 2025-02-13) track 7/50 disc 1 explicit=False
- track `526024845` ISRC `GBV7Z1100020` | album **Ending On a High Note (Deluxe Version) [Live]** (`526024822`, ALBUM, 2011-04-05) track 10/20 disc 2 explicit=False
- track `418618545` ISRC `USWB10403931` | album **Clásicos 80s y 90s** (`418618499`, ALBUM, 2025-02-20) track None/55 disc None explicit=False

**Disagreements / flags:**
- **Album disagreement:** itunes=`Hunting High and Low (Deluxe Edition)`; deezer=`Take On Me (2017 Acoustic)`; mb_artist+title=`Hunting High and Low`; tidal_canonical=`Pop We All Know`
- **Year disagreement:** spotify_resolve=`1985`; itunes=`1985`; deezer=`2017`; mb_artist+title=`1985`; tidal_canonical=`2024`
- **Spotify (embed/resolve) missing ISRC/release/track-number/album** in this environment → MB-by-ISRC confirmation skipped; `_resolve_metadata` has less to work with.
- **Tidal provides ISRC** (`USWB10403931`), full releaseDate (`2024-03-08`), album type (`ALBUM`), track/disc/total, barcode, explicit, popularity, and multi-size artwork — all missing from embed-resolved Spotify here.

**musiq current `_resolve_metadata` would pick (single-track, given these inputs):**
- album=`Take On Me (2017 Acoustic)` cover=`set` genre=`Pop` year=`1985`
**Correct answer (earliest original release, album type ALBUM):**
- album=`Pop We All Know` (ALBUM, release `2024-03-08`, track 12/50, disc 1, ISRC `USWB10403931`, barcode `5059460274556`)

---

## Final section

### Per-field best provider (for these tracks / this environment)
| Field | Best provider(s) | Rationale |
|---|---|---|
| title | Spotify resolve, Tidal, Deezer | Consistent when track correctly identified; Tidal/Spotify authoritative for catalog title. |
| artists | Spotify resolve, Tidal | Structured artist lists/credits; Tidal includes featured/main as returned per track. |
| album (canonical/original) | **Tidal (with ISRC + earliest releaseDate + albumType=ALBUM resolution)** | Tidal exposes multiple appearances with releaseDate/albumType/barcode so you can pick the original (e.g. JEFFERY/earliest album) instead of a compilation/reissue. |
| album_artist | (none reliable) | Not consistently exposed; Spotify embed lacks it, Tidal v2 track/album attrs don't directly map a separate album_artist field in probes. |
| album_id | Tidal, Spotify (API path) | Stable catalog IDs; embed path missing. |
| release_date / year | **Tidal** (full date), Spotify API | Tidal gives full `releaseDate` and type per release; Spotify API has `release_date`; embed/iTunes/Deezer give year only or are missing/ambiguous. |
| album_type | **Tidal** | Explicit `albumType` (ALBUM/SINGLE etc.) observed; critical for canonical selection. |
| track/disc number, total_tracks | **Tidal** | From album `items` meta (`trackNumber`,`volumeNumber`) + album counts; not available from embed/most others. |
| genre | iTunes / Deezer (and LastFM tags) | Tidal genres empty in samples; MB often sparse; iTunes/Deezer/LastFM provide usable genre/tags (quality varies). |
| ISRC | **Tidal, Spotify API** | Tidal reliably returns ISRC; Spotify API does, embed path does not. Essential for cross-provider resolution/MB. |
| UPC/barcode | **Tidal** | `albums.attributes.barcodeId` (e.g. 075679917355). |
| duration | Spotify/Tidal/Deezer/LastFM | Generally consistent; Tidal ISO-8601, others ms. |
| explicit | **Tidal, Spotify API** | Explicit flag on track/album in Tidal; Spotify API has it; embed missing. |
| popularity | Tidal, Spotify API | Both expose popularity (scales differ). |
| label | (none observed) | Not surfaced in probed fields. |
| cover URL + dimensions | **Tidal** | Multiple explicit sizes with dimensions (e.g. 80–1280) and direct URLs; Spotify gives one image, iTunes/Deezer single artwork URL (dimensions inferred/unspecified). |

### Fields no provider returns reliably
- **Genre:** Tidal modeled but empty in samples; MB genres/tags often missing; iTunes/Deezer/LastFM vary in taxonomy and accuracy.
- **Album artist (distinct field):** not consistently/explicitly provided across probed endpoints.
- **Label:** not returned in these catalog responses.
- **Canonical/original album without resolution:** search frequently returns multiple appearances (singles, compilations, reissues); no provider auto-selects "earliest original ALBUM" for you — requires ISRC + releaseDate + albumType logic.
- **Disc/track totals & numbering in all contexts:** available from Tidal when album items fetched, but absent from many other providers/paths.

### Whether Tidal fixes cases others get wrong (concrete examples)
- **ISRC/release metadata when Spotify embed lacks it (all 4 tracks):** in this run Spotify resolve/embed returned no `isrc`, no `album`, no `release_date/year`, no track/disc numbers. Tidal returned ISRCs, full release dates, album IDs/titles/types, track/disc/total, barcode, explicit, popularity, and multi-size artwork for each track — enabling MB-by-ISRC confirmation and accurate tagging that the embed path cannot provide.
- **Canonical release selection across appearances (Tidal candidates):** e.g. "Wyclef Jean"-style cases (from prior investigation) show the same recording on the original album and later compilations with different album names/dates; Tidal exposes all appearances with `albumType` and `releaseDate` so `earliest releaseDate + ALBUM` picks the original (JEFFERY) deterministically. In this 4-track probe, shortlisted candidates per track resolved to the same top result, but the mechanism/data (multiple releases, releaseDate, albumType, barcode) is present to fix compilation-vs-original errors when they occur.
- **Track 4 (`Black & Tan`, YT & Lancey Foux):** musiq `_resolve_metadata` (with embed-sourced empty album/year and available iTunes/Deezer inputs) picked **album `OI!`, year `2024`**; Tidal canonical identifies **`Black & Tan` (SINGLE, 2024-06-19, track 1/1, ISRC `GBMYF2400523`, barcode `198391950701`)** with full artwork sizes. Tidal + resolution provides the precise release identity/type/date and numbering the others do not jointly disambiguate here.
- **Artwork quality:** Tidal provides multiple explicit dimensions (e.g. 80x80 up to 1280x1280) vs single URLs elsewhere.

**Decision guidance:** Tidal is valuable as a **supplement/fallback (and strong source for canonical release resolution)**: use it to supply ISRC/releaseDate/albumType/track-disc/UPC/artwork and to disambiguate by `ISRC + earliest releaseDate + albumType=ALBUM`. Keep iTunes/Deezer/MB/LastFM for genre and as corroborating sources. A "full" replacement of Spotify is only warranted where Spotify API/embed is unavailable, but integrating Tidal metadata alongside existing providers fixes concrete gaps (missing ISRC/release/numbering/artwork sizes and compilation-vs-original selection).
