"""Remove stale ``.part`` files left in the library by interrupted writes.

Downloads and imports write to ``<final-name>.part`` next to the destination
and rename it into place on success. A crash between the copy and the rename
orphans that ``.part`` file. This module finds and (after confirmation)
deletes those orphans, while never touching an in-flight write: a ``.part``
file modified within the last ``min_age_seconds`` is assumed to still be in
progress and is left alone.
"""

from __future__ import annotations

import time
from pathlib import Path

import click

from musiq.audiofiles import AUDIO_EXTS, is_audio_part, scan_library
from musiq.display import console

# AUDIO_EXTS is re-exported for callers/tests that key off the supported set.
__all__ = [
    "AUDIO_EXTS",
    "DEFAULT_MIN_AGE_SECONDS",
    "clean_parts",
    "find_stale_parts",
    "is_stale_part",
]

DEFAULT_MIN_AGE_SECONDS = 3600


def _human_size(n: int) -> str:
    if n <= 0:
        return "--"
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f}M"
    return f"{n / 1024:.0f}K"


def is_stale_part(path: Path) -> bool:
    """True when *path* is an ``<audio-ext>.part`` temp file.

    Only the exact ``.part`` suffix on top of a supported audio extension
    qualifies (``song.mp3.part``, ``song.flac.part``, …). A plain ``.part``,
    a ``.part`` on a non-audio extension, or a normal audio file never does.
    """
    return is_audio_part(path)


def find_stale_parts(
    music_dir: Path,
    *,
    min_age_seconds: float = DEFAULT_MIN_AGE_SECONDS,
    now: float | None = None,
) -> list[Path]:
    """Return ``.part`` files under *music_dir* older than *min_age_seconds*.

    Only the tree rooted at *music_dir* is scanned. Files modified more
    recently than the threshold are treated as in-flight and skipped.
    """
    if now is None:
        now = time.time()
    found: list[Path] = []
    for path in scan_library(music_dir, audio=False).parts:
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if now - mtime < min_age_seconds:
            continue
        found.append(path)
    return sorted(found)


def clean_parts(
    music_dir: Path,
    *,
    min_age_seconds: float = DEFAULT_MIN_AGE_SECONDS,
    auto_yes: bool = False,
    now: float | None = None,
) -> int:
    """List stale ``.part`` files under *music_dir* and delete them.

    Always lists every candidate first, then asks for one confirmation (or
    proceeds straight away with *auto_yes*). Returns the number of files
    actually removed.
    """
    stale = find_stale_parts(
        music_dir, min_age_seconds=min_age_seconds, now=now
    )
    if not stale:
        console.print("[green]✓ No stale .part files found[/green]")
        return 0

    total_bytes = 0
    for path in stale:
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        total_bytes += size
        console.print(f"  [yellow]•[/yellow] {path} [dim]({_human_size(size)})[/dim]")

    console.print(
        f"[bold]{len(stale)} stale .part file(s)[/bold] "
        f"([cyan]{_human_size(total_bytes)}[/cyan] total)"
    )

    if not auto_yes and not click.confirm(
        f"Delete {len(stale)} file(s)?", default=False
    ):
        console.print("[yellow]Cancelled — nothing deleted[/yellow]")
        return 0

    deleted = 0
    freed = 0
    for path in stale:
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        try:
            path.unlink()
        except OSError as exc:
            console.print(f"[red]✖ Could not delete: {path} ({exc})[/red]")
            continue
        deleted += 1
        freed += size

    console.print(
        f"[green]✓ Removed {deleted} stale .part file(s)[/green], "
        f"freed [cyan]{_human_size(freed)}[/cyan]"
    )
    return deleted
