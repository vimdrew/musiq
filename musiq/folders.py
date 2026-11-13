"""Library folder integrity: detect and fix album-folder-vs-tag mismatches."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from musiq.audiofiles import AUDIO_EXTS
from musiq.config import music_dir
from musiq.display import console
from musiq.downloader import sanitize
from musiq.history import update_file_path
from musiq.utils import strip_track_prefix

# Curly single/double quotes that should be treated as their straight ASCII
# equivalents, so "Couldn't" and "Couldn’t" resolve to the same folder.
_CURLY_QUOTES = str.maketrans({
    "\u2018": "'",  # ‘
    "\u2019": "'",  # ’
    "\u201c": '"',  # “
    "\u201d": '"',  # ”
})


def normalize_quotes(text: str) -> str:
    """Map curly single/double quotes to straight ASCII (' and ")."""
    return text.translate(_CURLY_QUOTES)


def _file_key(name: str) -> str:
    """Comparison key for a file name, ignoring track prefix and quote style."""
    return normalize_quotes(strip_track_prefix(name)).casefold()


def _find_dir(parent: Path, name: str) -> Path | None:
    """Find a child directory of *parent* matching *name* modulo quote style."""
    if not parent.is_dir():
        return None
    wanted = normalize_quotes(name)
    for child in sorted(parent.iterdir()):
        if child.is_dir() and normalize_quotes(child.name) == wanted:
            return child
    return None


@dataclass
class FolderIssue:
    artist_folder: str
    album_folder: str
    tag_album: str
    target_folder: str
    files: list[Path] = field(repr=False, default_factory=list)
    category: str = ""  # "rename" | "merge" | "collision" | "mixed"
    untagged: list[Path] = field(repr=False, default_factory=list)


def _tag_text(tags, keys: tuple[str, ...]) -> str:
    for key in keys:
        try:
            value = tags.get(key)
        except Exception:
            continue
        if not value:
            continue
        if hasattr(value, "text"):
            value = value.text
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
        text = str(value).strip()
        if text:
            return text
    return ""


def _read_id3_tags(filepath: Path) -> tuple[str, str]:
    """Read album and title tags from any mutagen-supported audio file."""
    from mutagen import File as MutagenFile

    try:
        audio = MutagenFile(str(filepath))
        if audio is not None and audio.tags is not None:
            album = _tag_text(audio.tags, ("album", "TALB", "©alb", "ALBUM"))
            title = _tag_text(audio.tags, ("title", "TIT2", "©nam", "TITLE"))
            return album, title
    except Exception:
        pass

    # Fallback for MP3s without decodable audio frames (e.g. test fixtures).
    from mutagen.id3 import ID3

    try:
        tags = ID3(str(filepath))
    except Exception:
        return "", ""
    return _tag_text(tags, ("TALB",)), _tag_text(tags, ("TIT2",))


def scan_library(music_dir: Path) -> list[FolderIssue]:
    """Walk the library and return album folders whose name doesn't match the album tag.

    The rule is literal: for every album folder the folder name must equal
    the current album tag on the files inside it.  If it doesn't, that's a
    mismatch — the folder is renamed to match the tag.  No special case is
    made for singles (``- Single`` folders, tag == track title, etc.); a
    ``- Single`` suffix mismatch is just an ordinary mismatch.

    Handles the standard ``~/Music/<Artist>/<Album>/<files>`` layout only.
    Files at artist root or nested deeper than two levels are skipped.
    Files whose album tag differs from siblings in the same folder are
    flagged as ``mixed`` and excluded from automatic fixing — there is no
    single correct target to rename to in that case.

    When the target album folder already exists but a same-named file is
    NOT already inside it, the issue is classified as ``merge`` — the
    file(s) can be moved into the existing folder.  Only when a target
    file with the same name already exists is a ``collision`` reported.
    """
    issues: list[FolderIssue] = []

    if not music_dir.is_dir():
        return issues

    for artist_dir in sorted(p for p in music_dir.iterdir() if p.is_dir()):
        if artist_dir.name.startswith(".") or artist_dir.name in ("Books", "Audio"):
            continue

        # Group files by (artist_folder, album_folder) within this artist dir.
        # Values are (album_tag, title_tag) per file.
        album_groups: dict[str, dict[str, list[tuple[Path, str]]]] = {}
        # Audio files with no album tag, per album folder. A merge can only
        # move the tagged files, so these would be left behind.
        untagged: dict[str, list[Path]] = {}

        for ext in AUDIO_EXTS:
            for audio_file in artist_dir.rglob(f"*{ext}"):
                if not audio_file.is_file():
                    continue
                # Only accept standard depth: artist_dir/album_dir/file
                try:
                    rel = audio_file.relative_to(artist_dir)
                except ValueError:
                    continue
                if len(rel.parts) != 2:
                    # Nested deeper (audiobooks) or at artist root — skip
                    continue

                album_folder = rel.parts[0]
                album_tag, title_tag = _read_id3_tags(audio_file)
                if not album_tag:
                    untagged.setdefault(album_folder, []).append(audio_file)
                    continue

                groups = album_groups.setdefault(album_folder, {})
                groups.setdefault(album_tag, []).append((audio_file, title_tag))

        for album_folder, tag_entries in sorted(album_groups.items()):
            tags = list(tag_entries.keys())

            if len(tags) > 1:
                # Ambiguous: files inside one folder disagree on album tag.
                dominant = max(tags, key=lambda t: len(tag_entries[t]))
                all_files = [f for entries in tag_entries.values() for f, _ in entries]
                issues.append(FolderIssue(
                    artist_folder=artist_dir.name,
                    album_folder=album_folder,
                    tag_album=dominant,
                    target_folder=sanitize(normalize_quotes(dominant)),
                    files=all_files,
                    untagged=untagged.get(album_folder, []),
                    category="mixed",
                ))
                continue

            tag_album = tags[0]
            entries = tag_entries[tag_album]
            files = [f for f, _ in entries]
            target = sanitize(normalize_quotes(tag_album))

            # Already correct — the folder name matches what sanitize() would
            # produce, ignoring curly/straight quote differences.
            if normalize_quotes(album_folder) == target:
                continue

            # Collision check first — does a target folder already exist
            # (under either quote spelling)?
            target_dir = _find_dir(artist_dir, target)
            if target_dir is not None and target_dir.name != album_folder:
                # A same-named file already inside the target → real conflict.
                existing_names = {
                    _file_key(f.name)
                    for f in target_dir.iterdir()
                    if f.is_file()
                }
                if any(_file_key(f.name) in existing_names for f in files):
                    category = "collision"
                else:
                    # Folder exists but the file doesn't — safe to move into it.
                    category = "merge"
            else:
                category = "rename"

            issues.append(FolderIssue(
                artist_folder=artist_dir.name,
                album_folder=album_folder,
                tag_album=tag_album,
                target_folder=target,
                files=files,
                untagged=untagged.get(album_folder, []),
                category=category,
            ))

    return issues


def rename_folder(issue: FolderIssue, *, dry_run: bool = True) -> str:
    """Rename an album folder to match its album tag, or merge its files
    into an existing target folder.

    Applies to ``rename``, ``merge`` and ``collision`` issues alike: when
    the target folder already exists, every source file is moved in unless
    a same-named file is already there.  Only those colliding files are
    skipped (and reported) — the rest of the folder still moves.

    A merge into an existing folder is refused (``"blocked"``) when the
    source folder holds untagged audio files: there is no way to know
    whether they belong in the target, and moving the tagged files would
    strand them.

    Returns one of: ``"pending"``, ``"renamed"``, ``"merged"``,
    ``"collision"``, ``"blocked"``, ``"skipped"``, ``"failed"``.
    """
    if issue.category not in ("rename", "merge", "collision"):
        return "skipped"

    if dry_run:
        return "pending"

    artist_path = music_dir() / issue.artist_folder
    source = artist_path / issue.album_folder
    target = artist_path / issue.target_folder
    # Find the target folder even if it's spelled with different quote
    # characters (e.g. "Couldn’t" vs "Couldn't").
    existing_target = _find_dir(artist_path, issue.target_folder)

    if existing_target is not None and existing_target != source:
        target = existing_target
        if not source.is_dir():
            console.print(f"[red]✖ Source folder not found:[/red] {source}")
            return "failed"

        if issue.untagged:
            # Without an album tag there is no way to know these files belong
            # in the target folder, so a partial move would strand them.
            console.print(
                f"[yellow]⚠ Skipping merge — {len(issue.untagged)} untagged "
                f"file(s) in {source}; tag or move them first[/yellow]"
            )
            return "blocked"

        # Target folder exists — move in every file unless a same-named file
        # is already there (the true conflict).  Colliding files are skipped
        # and reported, the others still move.
        existing_names = {
            _file_key(f.name)
            for f in target.iterdir()
            if f.is_file()
        }
        to_move = [
            f for f in issue.files
            if _file_key(f.name) not in existing_names
        ]
        blocking = [
            f for f in issue.files
            if _file_key(f.name) in existing_names
        ]

        for f in blocking:
            console.print(
                f"[yellow]⚠ Collision — '{f.name}' already exists, "
                f"skipping:[/yellow] {target}"
            )

        if not to_move:
            return "collision"

        try:
            for f in to_move:
                new_path = target / f.name
                f.rename(new_path)
                update_file_path(str(f), str(new_path))
            try:
                source.rmdir()
            except OSError:
                pass
            if blocking:
                console.print(
                    f"[yellow]⚠ Partially moved — {len(blocking)} file(s) "
                    f"skipped:[/yellow] {source} → {target}"
                )
                return "collision"
            console.print(f"[green]✓ Merged:[/green] {source} → {target}")
            return "merged"
        except Exception as exc:
            console.print(f"[red]✖ Failed to merge {source}: {exc}[/red]")
            return "failed"

    if not source.is_dir():
        console.print(f"[red]✖ Source folder not found:[/red] {source}")
        return "failed"

    # Capture every file that will move (including deeper-nested and
    # non-audio ones) so history rows can be repointed in the same
    # operation as the rename.
    moved = [
        (f, target / f.relative_to(source))
        for f in source.rglob("*")
        if f.is_file()
    ]
    try:
        source.rename(target)
    except Exception as exc:
        console.print(f"[red]✖ Failed to rename {source}: {exc}[/red]")
        return "failed"

    for old, new in moved:
        update_file_path(str(old), str(new))
    console.print(f"[green]✓ Renamed:[/green] {source} → {target}")
    return "renamed"
