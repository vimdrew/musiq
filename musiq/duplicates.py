import re
from dataclasses import dataclass
from pathlib import Path

import click
from rich.markup import escape
from rich.table import Table

from musiq.audiofiles import read_audio_tags, scan_library
from musiq.display import console, make_progress
from musiq.history import get_all_downloads, remove_download_by_path
from musiq.spotify import _spotify_client

_FEAT_RE = re.compile(
    r"\s*(?:\(|\[)?\s*(?:feat\.?|featuring|ft\.?)\b[^)\]]*(?:\)|\])?$",
    re.IGNORECASE,
)
_PAREN_RE = re.compile(r"\(\s*[^)]*\s*\)\s*$")
_BARE_SUFFIX = re.compile(
    r"\s*[-\u2013\u2014]\s*(?:"
    r"remaster(?:ed)?|\d{4}\s+remaster(?:ed)?|\d{4}|live|remix|"
    r"deluxe(?: edition)?|radio edit|edit|acoustic(?: version)?|"
    r"instrumental|demo(?: version)?|single version|album version|bonus track"
    r")$",
    re.IGNORECASE,
)
_TRAILING_SEP_RE = re.compile(r"[\s\-–—]+$")

_GENERIC_ALBUMS = {"", "playlist", "unknown", "various artists", "single", "ep"}

# Score bonus for a lossless copy, so it outranks a lossy one at matching
# duration (a 320k MP3 and a FLAC otherwise score identically).
_LOSSLESS_BONUS = 1.0

# Human labels for whichever scored factor made one file the KEEP.
_REASON_LABELS = {
    "lossless": "lossless",
    "duration": "closer duration",
    "bitrate": "higher bitrate",
    "album": "album tag",
    "track": "track number",
    "art": "cover art",
}


@dataclass
class TrackFile:
    path: Path
    mtime: float
    title: str = ""
    artist: str = ""
    album: str = ""
    track_num: int = 0
    has_art: bool = False
    duration_sec: float = 0.0
    bitrate_kbps: float = 0.0
    size_bytes: int = 0
    score: float = 0.0
    lossless: bool = False
    isrc: str = ""
    mbid: str = ""
    keep_reason: str = ""


def _norm_key(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum() or ch == " ").strip()


def _strip_qualifiers(text: str) -> str:
    s = text.strip()
    for _ in range(10):
        cand = s
        cand = _FEAT_RE.sub(" ", cand)
        cand = _PAREN_RE.sub(" ", cand)
        cand = _BARE_SUFFIX.sub(" ", cand)
        cand = _TRAILING_SEP_RE.sub("", cand.strip())
        cand = cand.strip()
        if not cand:
            return s
        if cand == s:
            return cand
        s = cand
    return s


def _group_key(artist: str, title: str, album: str) -> str:
    a = _norm_key(_strip_qualifiers(artist))
    t = _norm_key(_strip_qualifiers(title))
    b = _norm_key(album)
    return f"{a}\n{t}\n{b}"


def _same_recording(a: TrackFile, b: TrackFile) -> bool:
    """Two files are duplicates only if their durations agree (or IDs match)."""
    if a.isrc and b.isrc and a.isrc == b.isrc:
        return True
    if a.mbid and b.mbid and a.mbid == b.mbid:
        return True
    if a.duration_sec <= 0 or b.duration_sec <= 0:
        return False
    return abs(a.duration_sec - b.duration_sec) <= 2.0


def _partition_recordings(members: list[TrackFile]) -> list[list[TrackFile]]:
    """Split same artist/title/album files into recordings that actually match."""
    subgroups: list[list[TrackFile]] = []
    for rec in members:
        for subgroup in subgroups:
            if any(_same_recording(rec, other) for other in subgroup):
                subgroup.append(rec)
                break
        else:
            subgroups.append([rec])
    return subgroups


def _score_components(r: TrackFile, official_duration_ms: int | None) -> dict[str, float]:
    """Per-factor score, so a KEEP decision can explain which factor decided it."""
    album_key = _norm_key(r.album)
    if official_duration_ms and r.duration_sec > 0:
        drift = abs(r.duration_sec - official_duration_ms / 1000)
        duration_score = 3.0 * max(0.0, 1.0 - drift / 30)
    else:
        duration_score = 0.0
    if r.bitrate_kbps:
        bitrate_score = 1.5 * min(1.0, r.bitrate_kbps / 320)
    elif r.size_bytes:
        bitrate_score = 1.5 * min(1.0, r.size_bytes / (8 * 1024 * 1024))
    else:
        bitrate_score = 0.0
    return {
        "album": 2.0 if album_key and album_key not in _GENERIC_ALBUMS else 0.0,
        "track": 1.5 if r.track_num and r.track_num > 0 else 0.0,
        "art": 1.5 if r.has_art else 0.0,
        "duration": duration_score,
        # A lossless copy always beats a lossy one that ties on everything
        # else (e.g. a 320k MP3 and a FLAC at the same duration).
        "lossless": _LOSSLESS_BONUS if r.lossless else 0.0,
        "bitrate": bitrate_score,
    }


def _score_file(r: TrackFile, official_duration_ms: int | None) -> float:
    return round(sum(_score_components(r, official_duration_ms).values()), 3)


def _rank_key(r: TrackFile) -> tuple:
    """Total order for picking the copy to keep; independent of input order."""
    return (
        -r.score,
        not r.lossless,
        -r.bitrate_kbps,
        -r.size_bytes,
        r.mtime,
        str(r.path),
    )


def _keep_reason(
    best: TrackFile, other: TrackFile, durations: dict[str, int]
) -> str:
    """Explain why *best* is kept over *other* (the runner-up)."""
    best_c = _score_components(best, durations.get(str(best.path)))
    other_c = _score_components(other, durations.get(str(other.path)))
    for key in ("lossless", "duration", "bitrate", "album", "track", "art"):
        if best_c[key] > other_c[key]:
            return _REASON_LABELS[key]
    # Every scored factor ties — the deterministic tie-breakers decide.
    if best.bitrate_kbps != other.bitrate_kbps:
        return "higher bitrate"
    if best.size_bytes != other.size_bytes:
        return "larger file"
    if best.mtime != other.mtime:
        return "older copy"
    return "first by path"


def _read_track(path: Path) -> TrackFile | None:
    try:
        tags = read_audio_tags(path)
        st = path.stat()
    except Exception:
        return None
    title = (tags.get("title") or "").strip()
    artist = (tags.get("artist") or "").strip()
    if not title or not artist:
        return None

    return TrackFile(
        path=path,
        mtime=st.st_mtime,
        title=title,
        artist=artist,
        album=(tags.get("album") or "").strip(),
        track_num=int(tags.get("track_num") or 0),
        has_art=bool(tags.get("has_art")),
        duration_sec=float(tags.get("duration_sec") or 0.0),
        bitrate_kbps=float(tags.get("bitrate_kbps") or 0.0),
        size_bytes=int(st.st_size),
        lossless=bool(tags.get("lossless")),
        isrc=tags.get("isrc") or "",
        mbid=tags.get("mbid") or "",
    )


def _human_size(n: int) -> str:
    if n <= 0:
        return "--"
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f}M"
    return f"{n / 1024:.0f}K"


def _print_group(group: list[TrackFile], music_dir: Path) -> None:
    console.print(
        f"\n[bold]{escape(group[0].title)}[/bold] — "
        f"[cyan]{escape(group[0].artist)}[/cyan]"
    )
    table = Table(box=None)
    table.add_column("#", style="dim")
    table.add_column("File", style="white")
    table.add_column("Album", style="magenta")
    table.add_column("Duration", style="cyan")
    table.add_column("Bitrate", justify="right")
    table.add_column("Size", justify="right")
    table.add_column("Score", justify="right")
    table.add_column("Mark", style="bold")
    for i, r in enumerate(group, 1):
        rel = str(r.path.relative_to(music_dir))
        dur = f"{int(r.duration_sec // 60)}:{int(r.duration_sec % 60):02d}" if r.duration_sec else "--:--"
        bit = f"{r.bitrate_kbps:.0f}k" if r.bitrate_kbps else "--"
        if i == 1:
            mark = "[green]KEEP[/green]"
            if r.keep_reason:
                mark += f" [dim]({r.keep_reason})[/dim]"
        else:
            mark = "[yellow]DELETE?[/yellow]"
        table.add_row(
            str(i),
            escape(rel),
            escape(r.album or ""),
            dur,
            bit,
            _human_size(r.size_bytes),
            f"{r.score:.2f}",
            mark,
        )
    console.print(table)


def _official_duration_map(paths: set[str]) -> dict[str, int]:
    """Map absolute audio path -> official duration_ms, using history spotify_ids."""
    if not _spotify_client.configured:
        return {}
    try:
        rows = get_all_downloads()
    except Exception:
        return {}
    path_to_sid: dict[str, str] = {}
    for row in rows:
        sid, fp = row[0], row[4]
        if sid and fp:
            path_to_sid[str(Path(fp))] = sid
    result: dict[str, int] = {}
    cache: dict[str, int | None] = {}
    for p in paths:
        sid = path_to_sid.get(p)
        if not sid:
            continue
        if sid not in cache:
            cache[sid] = None
            try:
                data = _spotify_client.get_track(sid)
            except Exception:
                data = None
            if data and data.get("duration_ms"):
                cache[sid] = int(data["duration_ms"])
        if cache[sid]:
            result[p] = cache[sid]
    return result


def _parse_delete_choice(raw: str, group_size: int) -> set[int] | None:
    """Parse the delete-prompt reply into 1-based file indexes.

    None means delete nothing. 'y'/'all' selects every file except #1.
    Numbers (optionally comma/space/range separated) select specific files.
    """
    cmd = raw.strip().lower()
    if not cmd:
        return None
    if cmd in ("y", "yes", "all", "a"):
        return set(range(2, group_size + 1))
    if cmd in ("n", "no", "none", "s", "skip", "0", "cancel"):
        return None
    normalized = re.sub(r"[;,\s]+", ",", raw.strip()).strip(",")
    selected: set[int] = set()
    try:
        for token in normalized.split(","):
            if not token:
                continue
            if "-" in token:
                lo_s, _, hi_s = token.partition("-")
                lo, hi = int(lo_s), int(hi_s)
                selected.update(range(lo, hi + 1))
            else:
                selected.add(int(token))
    except ValueError:
        return None
    return {i for i in selected if 1 <= i <= group_size}


def _delete_paths(paths: list[Path]) -> tuple[list[Path], list[Path]]:
    deleted: list[Path] = []
    skipped: list[Path] = []
    for p in paths:
        if not p.exists():
            skipped.append(p)
            continue
        try:
            p.unlink()
        except OSError as exc:
            console.print(f"[red]✖ Could not delete: {p} ({exc})[/red]")
            skipped.append(p)
            continue
        try:
            remove_download_by_path(str(p))
        except Exception:
            pass
        deleted.append(p)
    return deleted, skipped


def dedupe(music_dir: Path, auto_yes: bool = False) -> int:
    """Scan music_dir for duplicate tracks, print groups, and delete extras."""
    files = scan_library(music_dir, parts=False).audio
    if not files:
        console.print("[yellow]No audio files found in library[/yellow]")
        return 0

    records: list[TrackFile] = []
    with make_progress() as progress:
        task = progress.add_task("[cyan]Scanning library...", total=len(files))
        for p in files:
            rec = _read_track(p)
            if rec is not None:
                records.append(rec)
            progress.advance(task)

    raw: dict[str, list[TrackFile]] = {}
    for rec in records:
        raw.setdefault(_group_key(rec.artist, rec.title, rec.album), []).append(rec)

    dup_paths = {
        str(r.path)
        for members in raw.values()
        if len(members) >= 2
        for r in members
    }
    durations = _official_duration_map(dup_paths)

    groups: list[list[TrackFile]] = []
    for members in raw.values():
        if len(members) < 2:
            continue
        for subgroup in _partition_recordings(members):
            if len(subgroup) < 2:
                continue
            for r in subgroup:
                r.score = _score_file(r, durations.get(str(r.path)))
            subgroup.sort(key=_rank_key)
            subgroup[0].keep_reason = _keep_reason(
                subgroup[0], subgroup[1], durations
            )
            groups.append(list(subgroup))
    groups.sort(key=lambda g: (g[0].artist, g[0].title))

    if not groups:
        console.print("[green]No duplicates found[/green]")
        return 0

    total_deleted = 0
    total_skipped = 0
    for group in groups:
        _print_group(group, music_dir)
        to_delete: list[Path] = []
        if auto_yes:
            if click.confirm(f"Delete {len(group) - 1} files?", default=False):
                to_delete = [r.path for r in group[1:]]
        else:
            answer = click.prompt(
                "Delete which file(s)? (numbers like 2,3 | y = all except #1 | n = skip)",
                default="n",
                show_default=False,
                type=str,
            )
            indexes = _parse_delete_choice(answer, len(group))
            if indexes:
                for i in sorted(indexes):
                    console.print(f"  [yellow]✖ Marked for delete:[/yellow] #{i} {group[i - 1].path}")
                to_delete = [group[i - 1].path for i in sorted(indexes)]
        if to_delete:
            deleted, skipped = _delete_paths(to_delete)
            for p in deleted:
                console.print(f"[green]✓ Deleted:[/green] {p}")
            for p in skipped:
                console.print(f"[yellow]⚠ Already gone:[/yellow] {p}")
            total_deleted += len(deleted)
            total_skipped += len(skipped)
        else:
            console.print("[dim]Skipped[/dim]")

    summary = (
        f"\n[bold]Duplicates scan complete.[/bold] {len(groups)} group(s), "
        f"[green]{total_deleted} file(s) deleted[/green]"
    )
    if total_skipped:
        summary += f", [yellow]{total_skipped} already gone[/yellow]"
    console.print(summary)
    return total_deleted