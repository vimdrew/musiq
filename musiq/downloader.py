import os
import re
import shutil
import tempfile
import threading
from contextlib import nullcontext
from pathlib import Path

from musiq.config import music_dir, user_config
from musiq.display import (
    console,
    download_result_line,
    make_download_progress,
    set_verbose,
    vprint,
)
from musiq.deezer import fetch_track_metadata as deezer_search
from musiq.history import track_exists, get_file_path, add_download, insert_perf
from musiq.itunes import fetch_metadata as itunes_search
from musiq.perf import Timer, PerfRecord
from musiq.spotify import resolve_entity
from musiq.tagger import tag_file
from musiq.youtube import YDL_YOUTUBE_EXTRACTOR_ARGS, search_best_audio
from musiq.ytmusic import search_song

MUSIQ_DIR = Path.home() / ".musiq"

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*]')
_CONFIDENCE_THRESHOLD = 0.6
_DEEZER_CONFIDENCE = 0.9
_MB_JOIN_TIMEOUT = 2.0


def _load_config() -> dict[str, str]:
    return user_config()


def _cookies_browser() -> str | None:
    """Browser to pull YouTube cookies from (opt-in), or None if unset.

    Env var takes priority over the config file, mirroring the other
    config options.
    """
    value = os.environ.get("YTDLP_COOKIES_BROWSER")
    if value:
        return value.strip()
    cfg = _load_config()
    return cfg.get("YTDLP_COOKIES_BROWSER") or None


def _cookies_file() -> str | None:
    """Path to a cookies.txt file (opt-in), or None if unset.

    Env var takes priority over the config file, mirroring the other
    config options.
    """
    value = os.environ.get("YTDLP_COOKIES_FILE")
    if value:
        return value.strip()
    cfg = _load_config()
    return cfg.get("YTDLP_COOKIES_FILE") or None


_cookies_file_warned = False


def _warn_cookies_file_missing() -> None:
    """Log a missing cookies file warning once per process, not per track."""
    global _cookies_file_warned
    if _cookies_file_warned:
        return
    path = _cookies_file()
    if path and not Path(path).expanduser().is_file():
        console.print(
            f"[yellow]⚠ Cookies file not found: {path}[/yellow]\n"
            f"[yellow]  Age-restricted downloads may fail. Export cookies with e.g. "
            f"'yt-dlp --cookies-from-browser chromium --cookies {path}'.[/yellow]"
        )
        _cookies_file_warned = True


_mb_no_isrc_warned = False


def _warn_mb_no_isrc() -> None:
    """Log a missing-ISRC note once per process, not per track. Album and
    playlist flows don't carry ISRC (only the single-track API and search
    paths do), so confirmation rarely applies there."""
    global _mb_no_isrc_warned
    if _mb_no_isrc_warned:
        return
    vprint(
        "[dim][mb] no ISRC in Spotify metadata — MusicBrainz confirmation skipped[/dim]"
    )
    _mb_no_isrc_warned = True


def _short_error(exc: BaseException) -> str:
    """Collapse a possibly multi-line exception into one short line.

    yt-dlp/requests errors often carry several lines of context; the final
    failure line should stay readable and not dump a traceback.
    """
    text = " ".join(str(exc).split()) or exc.__class__.__name__
    if len(text) > 160:
        text = text[:157] + "..."
    return text


def sanitize(name: str) -> str:
    """Make a name safe for use in a folder/file path.

    Keeps the original casing so paths use the exact artist/album name
    provided by Spotify (its canonical casing) rather than a lowercased
    derivation from scraped text.
    """
    return _INVALID_CHARS.sub("_", name.strip())


def _unique_path(base: Path, *, reserved: set[str] | None = None) -> Path:
    """Return ``base``, or ``base`` with ``" (2)"``, ``" (3)"``, ... when taken.

    A name is taken when the file exists on disk or — for parallel
    downloads — when another worker has already reserved it this run
    (``reserved``).
    """
    def taken(p: Path) -> bool:
        return p.exists() or (reserved is not None and str(p) in reserved)

    if not taken(base):
        return base
    n = 2
    while True:
        candidate = base.with_name(f"{base.stem} ({n}){base.suffix}")
        if not taken(candidate):
            return candidate
        n += 1


# Output-path reservation for parallel downloads. Two workers on the same
# artist+title would both see "<stem>.flac" missing and both pick it; the
# lock makes the exists-check + ``_unique_path`` + reserve one atomic step,
# and the set lets the next worker see a name already spoken for and move
# on to "<stem> (2).flac". The download and tagging stay outside the lock,
# so ``--workers`` keeps its parallelism.
_path_reservation_lock = threading.Lock()
_reserved_paths: set[str] = set()


def _claim_output_path(
    album_dir: Path, out_stem: str, *, track_id: str, force: bool
) -> tuple[Path, bool, bool]:
    """Atomically pick a free output path and reserve it.

    Returns ``(path, skip, overwrite)``. ``skip`` is True when this exact
    track already owns ``<stem>.flac`` and ``force`` is off — the caller then
    drops the download instead of overwriting it. ``overwrite`` is True when
    ``force`` deliberately targets that same existing file in place; every
    other returned path is freshly picked and must not clobber anything.
    """
    with _path_reservation_lock:
        base = album_dir / f"{out_stem}.flac"
        overwrite = False
        if base.exists():
            same_track = bool(track_id) and get_file_path(track_id) == str(base)
            if same_track and not force:
                return base, True, False
            if same_track:
                overwrite = True
            else:
                base = _unique_path(base, reserved=_reserved_paths)
        else:
            base = _unique_path(base, reserved=_reserved_paths)
        _reserved_paths.add(str(base))
        return base, False, overwrite


def _place_unique(part_path: Path, final_path: Path, base: Path) -> Path:
    """Move *part_path* to a free name without clobbering an existing file.

    ``os.replace`` overwrites silently, so a file that appeared after the
    name was reserved would be destroyed. The destination name is instead
    reserved atomically with ``O_CREAT | O_EXCL`` (which fails on an existing
    file), then the finished part is ``os.replace``d over that placeholder.
    This deliberately avoids ``os.link``: hard links aren't supported on
    exFAT/FAT32 and some network mounts, where a fresh download would
    otherwise fail. A collision moves on to the next ``(N)`` name; any other
    OS error removes the placeholder and re-raises, leaving *part_path*
    intact for the caller. Returns the path actually written.
    """
    while True:
        try:
            fd = os.open(final_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            with _path_reservation_lock:
                final_path = _unique_path(base, reserved=_reserved_paths)
                _reserved_paths.add(str(final_path))
            continue
        try:
            os.close(fd)
            os.replace(part_path, final_path)
        except OSError:
            # The placeholder was created but the move failed; drop it so no
            # zero-byte file is left behind and keep the finished part.
            try:
                os.unlink(final_path)
            except OSError:
                pass
            raise
        return final_path


def primary_artist(artist: str) -> str:
    return artist.split(",")[0].strip()


def _folder_artist(meta: dict, artist: str) -> str:
    """Artist used for the output folder.

    For album downloads the primary artist comes from the Spotify album
    object (album_artist) so every track lands in the same folder. Other
    sources fall back to the track's own primary artist.
    """
    if meta.get("album_artist"):
        return primary_artist(meta["album_artist"])
    return primary_artist(artist)


def _join_artists(meta: dict) -> str:
    artists = meta.get("artists") or []
    if artists:
        return ", ".join(artists)
    return meta.get("artist", "Unknown Artist")


def _resolve_metadata(meta: dict, itunes_meta: dict, deezer_meta: dict, title: str) -> tuple[str, str, str, str]:
    """Resolve final album / cover / genre / year for tagging.

    Deezer is preferred where it supplies a value at confidence >= 0.9
    (matching the weak-match threshold used by retag); otherwise the
    existing iTunes-based resolution is used byte-for-byte.
    """
    deezer_confident = (
        deezer_meta.get("ok", False)
        and deezer_meta.get("confidence", 0.0) >= _DEEZER_CONFIDENCE
    )

    album = meta.get("album") or ""
    if meta.get("_album_locked"):
        # Album batch: the canonical album (majority-voted across the whole
        # batch in _enrich_album_batch) is authoritative — don't let a
        # per-track lookup tag this song with a different release.
        pass
    elif deezer_confident and deezer_meta.get("album"):
        album = deezer_meta["album"]
    elif album.endswith("- Single") and itunes_meta.get("album"):
        album = itunes_meta["album"]
    elif not album:
        album = itunes_meta.get("album") or f"{title} - Single"

    cover_url = meta.get("cover_url")
    if cover_url is None and deezer_confident and deezer_meta.get("artwork_url"):
        cover_url = deezer_meta["artwork_url"]
    if cover_url is None and itunes_meta.get("artwork_url"):
        cover_url = itunes_meta["artwork_url"]
    if cover_url is None:
        cover_url = ""

    spotify_year = meta.get("year")
    confidence = itunes_meta.get("confidence", 0.0)

    if deezer_confident and deezer_meta.get("genre"):
        genre = deezer_meta["genre"]
    elif confidence >= _CONFIDENCE_THRESHOLD:
        genre = itunes_meta.get("genre", "")
    else:
        genre = meta.get("resolved_genre") or itunes_meta.get("genre", "")

    if spotify_year:
        year = spotify_year
    elif deezer_confident and deezer_meta.get("year"):
        year = deezer_meta["year"]
    elif confidence >= _CONFIDENCE_THRESHOLD:
        year = itunes_meta.get("year", "")
    else:
        year = meta.get("resolved_year") or itunes_meta.get("year", "")

    return album, cover_url, genre, year


def _canonical_album(tracks: list[dict]) -> str:
    """Majority-vote the album name across an album batch.

    Every track contributes its Spotify album plus any confident Deezer /
    iTunes album returned for that track. The most common name wins, so a
    track whose per-track lookup landed on a single / EP / compilation no
    longer tags itself with a one-off album name. Tie-breaks: the exact
    Spotify album name first, then higher summed confidence, then more
    Deezer votes, then the first name in sorted order (deterministic).
    """
    votes: dict[str, int] = {}
    confidence: dict[str, float] = {}
    deezer_votes: dict[str, int] = {}
    spotify_album = tracks[0].get("album", "") if tracks else ""

    for track in tracks:
        candidates: list[tuple[str, float, bool]] = []  # (name, confidence, is_deezer)
        if track.get("album"):
            candidates.append((track["album"], 1.0, False))
        dm = track.get("_deezer_cache") or {}
        if dm.get("ok") and dm.get("confidence", 0.0) >= _DEEZER_CONFIDENCE and dm.get("album"):
            candidates.append((dm["album"], dm.get("confidence", 1.0), True))
        it = track.get("_itunes_cache") or {}
        if it.get("confidence", 0.0) >= _CONFIDENCE_THRESHOLD and it.get("album"):
            candidates.append((it["album"], it.get("confidence", 1.0), False))

        for name, conf, is_deezer in candidates:
            votes[name] = votes.get(name, 0) + 1
            confidence[name] = confidence.get(name, 0.0) + conf
            deezer_votes[name] = deezer_votes.get(name, 0) + int(is_deezer)

    if not votes:
        return spotify_album

    def key(name: str):
        return (
            votes[name],
            int(name == spotify_album),
            confidence[name],
            deezer_votes[name],
        )

    return max(sorted(votes), key=key)


def _lookup_batch(fn, tracks: list[dict]) -> list[dict]:
    """Run a per-track metadata lookup concurrently, preserving track order.

    The lookups are independent network calls, so a batch would otherwise
    pay their latency one track at a time. ``ThreadPoolExecutor.map`` yields
    results in input order, which keeps the vote accumulation below
    deterministic. A lookup that raises is treated as "no metadata" for
    that track rather than aborting the whole album.
    """
    from concurrent.futures import ThreadPoolExecutor

    if not tracks:
        return []

    def _safe(track: dict) -> dict:
        try:
            return fn(_join_artists(track), track.get("title", "")) or {}
        except Exception:
            return {}

    workers = min(3, len(tracks))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_safe, tracks))


def _enrich_album_batch(tracks: list[dict], *, no_itunes: bool = False, no_deezer: bool = False) -> None:
    """Enrich an album batch once, so every track shares one canonical album.

    Populates each track's ``_itunes_cache`` / ``_deezer_cache``, votes a
    canonical genre/year (iTunes) and a canonical album name across the
    whole batch, then locks the album so no individual track tags itself
    with a different release. Only applies to ``album`` sources — playlists
    legitimately span many albums and are left as-is.
    """
    if len(tracks) <= 1 or tracks[0].get("_source_type") != "album":
        return

    if not no_itunes:
        itunes_cache: dict[str, dict] = {}
        genre_votes: dict[str, int] = {}
        year_votes: dict[str, int] = {}
        vprint("[dim]Fetching iTunes metadata (genre/year enrichment)...[/dim]")
        for track, meta in zip(tracks, _lookup_batch(itunes_search, tracks)):
            if meta:
                sid = track.get("id", "")
                if sid:
                    itunes_cache[sid] = meta
                confidence = meta.get("confidence", 0.0)
                if confidence >= _CONFIDENCE_THRESHOLD:
                    if meta.get("genre"):
                        genre_votes[meta["genre"]] = genre_votes.get(meta["genre"], 0) + 1
                    if meta.get("year"):
                        year_votes[str(meta["year"])] = year_votes.get(str(meta["year"]), 0) + 1

        canonical_genre = max(genre_votes, key=genre_votes.get) if genre_votes else ""
        canonical_year = max(year_votes, key=year_votes.get) if year_votes else ""

        for track in tracks:
            track["resolved_genre"] = canonical_genre
            track["resolved_year"] = canonical_year
            track["_itunes_cache"] = itunes_cache.get(track.get("id", ""), {})

    if not no_deezer:
        deezer_cache: dict[str, dict] = {}
        vprint("[dim]Fetching Deezer metadata (album correction)...[/dim]")
        for track, dm in zip(tracks, _lookup_batch(deezer_search, tracks)):
            if dm and dm.get("ok"):
                sid = track.get("id", "")
                if sid:
                    deezer_cache[sid] = dm
        for track in tracks:
            track["_deezer_cache"] = deezer_cache.get(track.get("id", ""), {})

    canonical_album = _canonical_album(tracks)
    if canonical_album:
        for track in tracks:
            track["album"] = canonical_album
            track["_album_locked"] = True


def _build_ydl_opts(temp_dir: Path) -> dict:
    """Build the shared yt-dlp options for FLAC (lossless) conversion.

    ``preferredquality`` is deliberately absent: it maps to FFmpeg's lossy
    ``-q:a`` and has no meaning for FLAC. Applies whatever cookie
    configuration the user has opted into, so age-restricted downloads
    behave the same across every command.
    """
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(temp_dir / "%(title)s.%(ext)s"),
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "flac",
            }
        ],
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "extractor_args": YDL_YOUTUBE_EXTRACTOR_ARGS,
    }
    cookies_file = _cookies_file()
    if cookies_file:
        opts["cookiefile"] = cookies_file
        _warn_cookies_file_missing()
    else:
        cookies_browser = _cookies_browser()
        if cookies_browser:
            opts["cookiesfrombrowser"] = (cookies_browser,)
    return opts


def resolve_video(url: str) -> dict | None:
    """Fetch metadata for a YouTube URL without downloading any audio.

    Returns a tidy dict (video_id, title, uploader, upload_date,
    thumbnail, duration) or None if the video can't be resolved.
    """
    import yt_dlp

    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 15,
        "extractor_args": YDL_YOUTUBE_EXTRACTOR_ARGS,
    }
    cookies_file = _cookies_file()
    if cookies_file:
        opts["cookiefile"] = cookies_file
        _warn_cookies_file_missing()
    else:
        cookies_browser = _cookies_browser()
        if cookies_browser:
            opts["cookiesfrombrowser"] = (cookies_browser,)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if not info:
            return None
        return {
            "video_id": info.get("id") or "",
            "title": info.get("title") or "",
            "uploader": info.get("uploader") or info.get("channel") or "",
            "upload_date": info.get("upload_date") or "",
            "thumbnail": info.get("thumbnail") or "",
            "duration": info.get("duration") or 0,
        }
    except Exception as exc:
        console.print(f"[red]✖ Could not fetch video info: {exc}[/red]")
        return None


def _download_progress_hook(progress, task, state: dict):
    """yt-dlp progress hook driving a rich bar for one download.

    *state* records the last observed byte counts so the caller can print a
    persistent result line after the transient live bar is erased.
    """

    def hook(d: dict) -> None:
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            state["completed"] = d.get("downloaded_bytes") or 0
            if total:
                state["total"] = total
            update = {"completed": state["completed"]}
            if total:
                update["total"] = total
            progress.update(task, **update)
        elif status == "finished":
            total = (
                d.get("total_bytes")
                or d.get("total_bytes_estimate")
                or d.get("downloaded_bytes")
            )
            if total:
                state["completed"] = total
                state["total"] = total
                progress.update(task, total=total, completed=total)

    return hook


def _print_download_result(
    description: str,
    state: dict,
    *,
    failed: bool,
    speed_bps: float | None = None,
) -> None:
    """Print the persistent bar line for a finished download."""
    console.print(
        download_result_line(
            description,
            size=state.get("completed", 0),
            total=state.get("total") or None,
            speed_bps=speed_bps,
            failed=failed,
        )
    )


def _do_download(
    dl_url: str,
    ydl_opts: dict,
    title: str,
    artist: str,
    duration_sec: int,
    perf: PerfRecord,
    progress=None,
) -> tuple[Path, int] | None:
    """Download one track, then leave a persistent result line behind.

    *progress* is an existing rich ``Progress`` (shared by the parallel
    worker pool); when omitted a private one is created for this download.
    The live bar is transient, so the final size/speed are reprinted as a
    static line that stays on screen for completed and failed downloads.
    """
    created = progress is None
    if created:
        progress = make_download_progress()
    description = f"{artist} — {title}"
    state: dict[str, int] = {"completed": 0, "total": 0}
    with (progress if created else nullcontext(progress)):
        task = progress.add_task(description, total=None)
        hook = _download_progress_hook(progress, task, state)
        # Copy so the shared options dict isn't mutated across tracks.
        ydl_opts = {**ydl_opts, "progress_hooks": [hook]}
        with Timer() as t_dl:
            try:
                downloaded = _ytm_download(dl_url, ydl_opts)
                filesize_kb = int(downloaded.stat().st_size / 1024)
            except Exception as exc:
                progress.remove_task(task)
                t_dl.stop()
                perf.t_download_ms = t_dl.elapsed_ms
                perf.status = "failed"
                _print_download_result(description, state, failed=True)
                console.print(
                    f"[red]✖ {artist} — {title}: {_short_error(exc)}[/red]"
                )
                return None
            t_dl.stop()
            perf.t_download_ms = t_dl.elapsed_ms
            perf.filesize_kb = filesize_kb
            # FLAC is variable-bitrate; record the observed average instead
            # of the old hardcoded 320 kbps MP3 figure.
            perf.bitrate_kbps = int(filesize_kb * 8 / duration_sec) if duration_sec else 0
            progress.remove_task(task)
            size = filesize_kb * 1024
            elapsed_s = t_dl.elapsed_ms / 1000
            speed_bps = size / elapsed_s if elapsed_s else None
            _print_download_result(
                description,
                {"completed": size, "total": size},
                failed=False,
                speed_bps=speed_bps,
            )
            return downloaded, filesize_kb


def process_track(
    meta: dict,
    *,
    no_itunes: bool = False,
    no_deezer: bool = False,
    dry_run: bool = False,
    force: bool = False,
    perf_only: PerfRecord | None = None,
    verbose: bool = False,
    progress=None,
) -> dict:
    set_verbose(verbose)
    track_id = meta.get("id", "")
    title = meta.get("title", "Unknown")
    artist = _join_artists(meta)
    album = meta.get("album")
    track_num = meta.get("track_number", 1) or 1
    duration_ms = meta.get("duration_ms", 0) or 0
    cover_url = meta.get("cover_url")
    duration_sec = duration_ms // 1000

    perf = perf_only or PerfRecord(
        spotify_id=track_id,
        title=title,
        artist=artist,
        source="spotify_embed" if track_id else "fallback",
    )

    if not dry_run and not force and track_id and track_exists(track_id):
        console.print(f"[yellow]⚠ Already downloaded: {title} — skipping[/yellow]")
        perf.status = "skipped"
        insert_perf(perf)
        return {"status": "skipped", "title": title, "artist": artist, "duration": duration_sec}

    if dry_run:
        console.print(f"  [cyan]Would download:[/cyan] {title} — {artist}")
        return {"status": "dry-run", "title": title, "artist": artist, "duration": duration_sec}

    mb_thread = None
    mb_isrc = meta.get("isrc") or ""
    if mb_isrc and title != "Unknown":
        from musiq.musicbrainz import confirm_and_log
        deezer_cache = meta.get("_deezer_cache") or {}
        mb_genre = (
            meta.get("resolved_genre")
            or deezer_cache.get("genre")
            or (meta.get("_itunes_cache") or {}).get("genre")
            or ""
        )
        mb_thread = threading.Thread(
            target=confirm_and_log,
            args=(
                mb_isrc,
                title,
                meta.get("album") or "",
                mb_genre or None,
                "deezer"
                if deezer_cache.get("genre")
                else "itunes"
                if mb_genre
                else "none",
                duration_ms,
            ),
            daemon=True,
        )
        mb_thread.start()
    else:
        _warn_mb_no_isrc()

    with Timer() as total_timer:
        with Timer() as t_search:
            video_url = None
            if title != "Unknown":
                yt_result = search_song(title, artist)
                if yt_result:
                    video_url = f"https://www.youtube.com/watch?v={yt_result['video_id']}"
                else:
                    vprint(f"  [yellow]⚠ No YouTube Music match for {title} — {artist}, trying fallback[/yellow]")
        perf.t_search_ms = t_search.elapsed_ms

        itunes_meta = meta.get("_itunes_cache", {})
        itunes_cached = bool(itunes_meta)
        deezer_meta = meta.get("_deezer_cache", {})
        deezer_cached = bool(deezer_meta)
        fetch_itunes = not itunes_cached and not no_itunes
        fetch_deezer = not deezer_cached and not no_deezer

        temp_dir = Path(tempfile.mkdtemp(prefix="musiq_"))
        ydl_opts = _build_ydl_opts(temp_dir)
        dl_url = video_url or search_best_audio(title, artist, duration_sec) or f"ytsearch1:{title} {artist}"

        if fetch_itunes or fetch_deezer:
            from concurrent.futures import ThreadPoolExecutor
            with Timer() as itunes_timer:
                with ThreadPoolExecutor(max_workers=int(fetch_itunes) + int(fetch_deezer)) as ex:
                    itunes_future = ex.submit(itunes_search, artist, title) if fetch_itunes else None
                    deezer_future = ex.submit(deezer_search, artist, title) if fetch_deezer else None
                    dl_result = _do_download(dl_url, ydl_opts, title, artist, duration_sec, perf, progress)
                    if dl_result is None:
                        total_timer.stop()
                        perf.t_total_ms = total_timer.elapsed_ms
                        itunes_timer.stop()
                        perf.t_itunes_ms = itunes_timer.elapsed_ms if fetch_itunes else 0
                        insert_perf(perf)
                        shutil.rmtree(temp_dir, ignore_errors=True)
                        return {"status": "failed", "title": title, "artist": artist, "duration": duration_sec}
                    downloaded, filesize_kb = dl_result
                if itunes_future is not None:
                    itunes_meta = itunes_future.result()
                if deezer_future is not None:
                    deezer_meta = deezer_future.result()
            perf.t_itunes_ms = itunes_timer.elapsed_ms if fetch_itunes else 0
        else:
            perf.t_itunes_ms = 0
            dl_result = _do_download(dl_url, ydl_opts, title, artist, duration_sec, perf, progress)
            if dl_result is None:
                total_timer.stop()
                perf.t_total_ms = total_timer.elapsed_ms
                insert_perf(perf)
                shutil.rmtree(temp_dir, ignore_errors=True)
                return {"status": "failed", "title": title, "artist": artist, "duration": duration_sec}
            downloaded, filesize_kb = dl_result

        if mb_thread:
            mb_thread.join(timeout=_MB_JOIN_TIMEOUT)

        album, cover_url, genre, year = _resolve_metadata(meta, itunes_meta, deezer_meta, title)

        album_dir = music_dir() / sanitize(_folder_artist(meta, artist)) / sanitize(album)
        album_dir.mkdir(parents=True, exist_ok=True)
        # Track number lives in the tag only — filenames stay
        # "<Artist> - <Title>.flac" so the library isn't ordered by name.
        # The name uses the primary artist (the same one the folder uses);
        # the full artist list still goes into the artist tag.
        out_stem = f"{sanitize(primary_artist(artist))} - {sanitize(title)}"
        final_path, skip_existing, overwrite = _claim_output_path(
            album_dir, out_stem, track_id=track_id, force=force
        )

        if skip_existing:
            console.print(f"[yellow]⚠ File exists at destination, skipping: {title}[/yellow]")
            downloaded.unlink()
            shutil.rmtree(temp_dir, ignore_errors=True)
            total_timer.stop()
            perf.t_total_ms = total_timer.elapsed_ms
            perf.status = "skipped"
            insert_perf(perf)
            return {"status": "skipped", "title": title, "artist": artist, "duration": duration_sec}

        part_path = final_path.with_name(f"{final_path.name}.part")
        shutil.copy2(str(downloaded), str(part_path))
        downloaded.unlink()
        shutil.rmtree(temp_dir, ignore_errors=True)

        with Timer() as ttag:
            failure = ""
            try:
                tag_file(
                    part_path,
                    title=title,
                    artist=primary_artist(artist),
                    album=album,
                    track_number=track_num,
                    year=year,
                    genre=genre,
                    cover_url=cover_url,
                    artists=meta.get("artists") or None,
                    album_artist=_folder_artist(meta, artist),
                )
            except Exception as exc:
                part_path.unlink(missing_ok=True)
                failure = f"tagging failed ({_short_error(exc)})"
            if not failure:
                try:
                    if overwrite:
                        # --force on this track's own file: replace it in place.
                        os.replace(part_path, final_path)
                    else:
                        # Freshly picked name: never clobber a file that appeared
                        # at it since it was reserved.
                        final_path = _place_unique(
                            part_path, final_path, album_dir / f"{out_stem}.flac"
                        )
                except OSError as exc:
                    # Placement failed (permissions, read-only fs, ...). The
                    # finished download is kept so it can be recovered by
                    # hand; report the real OS error, not a tagging failure.
                    failure = (
                        f"could not save file ({_short_error(exc)}) "
                        f"— kept {part_path.name}"
                    )
            if failure:
                console.print(f"[red]✖ {artist} — {title}: {failure}[/red]")
                perf.t_tag_ms = ttag.elapsed_ms
                total_timer.stop()
                perf.t_total_ms = total_timer.elapsed_ms
                perf.status = "failed"
                insert_perf(perf)
                return {"status": "failed", "title": title, "artist": artist, "duration": duration_sec}
        perf.t_tag_ms = ttag.elapsed_ms

    perf.t_total_ms = total_timer.elapsed_ms
    perf.t_spotify_ms = perf.t_spotify_ms or 0
    perf.status = "ok"

    add_download(track_id, title, artist, album, str(final_path))
    insert_perf(perf)

    duration_str = f"{duration_sec // 60}:{duration_sec % 60:02d}" if duration_sec else "--:--"
    console.print(f"[green]✓[/green] {artist} — {title} ({duration_str})")

    return {"status": "downloaded", "title": title, "artist": artist, "duration": duration_sec}


def _ytm_download(query: str, ydl_opts: dict) -> Path:
    import yt_dlp

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(query, download=True)
        entry = info["entries"][0] if "entries" in info else info
        filename = ydl.prepare_filename(entry)
        path = Path(filename)
        # prepare_filename returns pre-post-processor path (e.g. .webm).
        # After FFmpegExtractAudio, the .flac is the real output.
        audio_exts = {".webm", ".m4a", ".opus", ".ogg", ".aac", ".wav", ".flac"}
        if path.suffix in audio_exts:
            return path.with_suffix(".flac")
        # Fallback: glob .flacs in the temp dir.
        # Assumes temp_dir is freshly created (mkdtemp above) so no stale files match.
        temp_dir = path.parent
        flac_files = sorted(temp_dir.glob("*.flac"))
        if flac_files:
            return flac_files[0]
        return path.with_suffix(".flac")


def download_tracks(
    tracks: list[dict],
    *,
    no_itunes: bool = False,
    no_deezer: bool = False,
    dry_run: bool = False,
    force: bool = False,
    workers: int = 3,
    verbose: bool = False,
) -> list[dict]:
    """Download an already-resolved track list.

    Shared by ``handle_url`` (track/album URLs) and the CLI playlist path.
    Handles the dry-run listing and album-batch enrichment, then uses the
    parallel pool for 3+ tracks when ``workers`` > 1, else a simple loop.
    """
    if not tracks:
        console.print("[red]✖ No tracks found from URL[/red]")
        return []

    if dry_run:
        console.print(f"\n[bold]Would download {len(tracks)} track(s):[/bold]")
        for t in tracks:
            a = _join_artists(t)
            console.print(f"  [cyan]{t.get('title', '?')}[/cyan] — {a}")
        return [{"status": "dry-run", "title": t.get("title", "?"), "artist": _join_artists(t), "duration": 0} for t in tracks]

    if len(tracks) > 1 and tracks[0].get("_source_type") == "album":
        _enrich_album_batch(tracks, no_itunes=no_itunes, no_deezer=no_deezer)

    if len(tracks) >= 3 and workers > 1:
        return _parallel_process(tracks, no_itunes=no_itunes, no_deezer=no_deezer, dry_run=False, force=force, workers=workers, verbose=verbose)
    results = []
    for t in tracks:
        r = process_track(t, no_itunes=no_itunes, no_deezer=no_deezer, dry_run=False, force=force, verbose=verbose)
        results.append(r)
    return results


def handle_url(
    url: str,
    *,
    no_itunes: bool = False,
    no_deezer: bool = False,
    dry_run: bool = False,
    force: bool = False,
    workers: int = 3,
    verbose: bool = False,
) -> list[dict]:
    MUSIQ_DIR.mkdir(parents=True, exist_ok=True)
    set_verbose(verbose)

    resolved = resolve_entity(url)
    if resolved is None:
        vprint("[yellow]Could not resolve Spotify URL. Falling back to fallback handler...[/yellow]")
        return _fallback_url(url, dry_run=dry_run, no_itunes=no_itunes, no_deezer=no_deezer, force=force, verbose=verbose)

    tracks = resolved if isinstance(resolved, list) else [resolved]
    return download_tracks(
        tracks,
        no_itunes=no_itunes,
        no_deezer=no_deezer,
        dry_run=dry_run,
        force=force,
        workers=workers,
        verbose=verbose,
    )


def _parallel_process(tracks: list[dict], **kwargs) -> list[dict]:
    from concurrent.futures import ThreadPoolExecutor

    total = len(tracks)
    results_map: dict[int, dict] = {}
    result_lock = threading.Lock()
    track_kwargs = {
        k: v
        for k, v in kwargs.items()
        if k in ("no_itunes", "no_deezer", "dry_run", "force", "perf_only", "verbose")
    }
    max_workers = kwargs.get("workers", 3)

    with make_download_progress() as progress:
        def worker(idx_track):
            idx, track = idx_track
            try:
                r = process_track(track, progress=progress, **track_kwargs)
            except Exception:
                r = {"status": "failed", "title": track.get("title", "?"), "artist": _join_artists(track), "duration": 0}
            with result_lock:
                results_map[idx] = r
            return r

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            list(pool.map(worker, enumerate(tracks)))

    return [results_map[i] for i in range(total)]


def _fallback_url(url: str, *, dry_run: bool = False, no_itunes: bool = False, no_deezer: bool = False, force: bool = False, verbose: bool = False) -> list[dict]:
    if dry_run:
        console.print(f"  [cyan]Would download from URL:[/cyan] {url}")
        return [{"status": "dry-run", "title": url, "artist": "?", "duration": 0}]

    import re as _re
    m = _re.search(r"spotify\.com/(track|album|playlist)/([A-Za-z0-9]+)", url)
    if not m:
        console.print("[red]✖ Could not parse Spotify URL[/red]")
        return []

    kind = m.group(1)
    sid = m.group(2)

    if kind in ("album", "playlist"):
        from musiq.spotify import resolve_embed_track_list, resolve_track
        try:
            tracks_data = resolve_embed_track_list(kind, sid)
            if tracks_data:
                tracks = []
                for entry in tracks_data:
                    t = resolve_track(f"https://open.spotify.com/track/{entry['id']}")
                    if t:
                        t["album"] = entry.get("album") or t.get("album") or ""
                        if entry.get("album_artist"):
                            t["album_artist"] = entry["album_artist"]
                        t["cover_url"] = t.get("cover_url") or entry.get("cover_url", "")
                        t["track_number"] = entry.get("track_number", 0) or 0
                        t["_source_type"] = kind
                        tracks.append(t)
                    else:
                        artist = entry.get("artist", "")
                        tracks.append({
                            "id": entry["id"],
                            "title": entry.get("title", ""),
                            "artist": artist,
                            "artists": [artist] if artist else [],
                            "album": entry.get("album", ""),
                            "album_artist": entry.get("album_artist", ""),
                            "track_number": entry.get("track_number", 0) or 0,
                            "duration_ms": entry.get("duration_ms", 0) or 0,
                            "cover_url": entry.get("cover_url", ""),
                            "year": "",
                            "release_date": "",
                            "explicit": False,
                            "_source_type": kind,
                        })
                if tracks:
                    # Same batch canonicalisation as the primary path: every
                    # track of a fallback album gets the majority-voted album.
                    if len(tracks) > 1 and kind == "album":
                        _enrich_album_batch(tracks, no_itunes=no_itunes, no_deezer=no_deezer)
                    return [
                        process_track(t, no_itunes=no_itunes, no_deezer=no_deezer, dry_run=False, force=force, verbose=verbose)
                        for t in tracks
                    ]
        except Exception as exc:
            vprint(f"[yellow]⚠ Fallback handler failed: {_short_error(exc)}[/yellow]")

    console.print(f"[red]✖ Could not resolve Spotify URL: {url}[/red]")
    return []


def handle_search_selection(
    song_meta: dict,
    *,
    no_itunes: bool = False,
    no_deezer: bool = False,
    dry_run: bool = False,
    force: bool = False,
    verbose: bool = False,
) -> dict:
    MUSIQ_DIR.mkdir(parents=True, exist_ok=True)
    set_verbose(verbose)
    from musiq.spotify import search_track_on_spotify, _spotify_client, _api_to_track_dict
    spotify_id = search_track_on_spotify(
        song_meta.get("title", ""),
        song_meta.get("artist", ""),
    )
    meta = {
        "id": spotify_id or "",
        "title": song_meta.get("title", ""),
        "artist": song_meta.get("artist", ""),
        "artists": song_meta.get("artists", [song_meta.get("artist", "")]),
        "album": song_meta.get("album", "Unknown"),
        "track_number": 0,
        "duration_ms": song_meta.get("duration_ms", 0),
        "cover_url": song_meta.get("cover_url", ""),
    }
    if spotify_id:
        track_data = _spotify_client.get_track(spotify_id)
        if track_data:
            meta = _api_to_track_dict(track_data, spotify_id)
    return process_track(meta, no_itunes=no_itunes, no_deezer=no_deezer, dry_run=dry_run, force=force, verbose=verbose)
