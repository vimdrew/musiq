"""Format-agnostic helpers for the audio formats musiq supports.

The tag *names* differ per container (ID3 for MP3, MP4 atoms for M4A, Vorbis
comments for FLAC/Ogg/Opus). This module hides that so callers can read the
same logical fields from any supported format instead of assuming MP3.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

# Formats the pipeline knows how to read/tag, and therefore scans for.
AUDIO_EXTS = {".mp3", ".m4a", ".flac", ".ogg", ".opus"}

# Extensions that are lossless by definition. (ALAC inside an .m4a is caught
# separately via the MP4 codec.)
_LOSSLESS_EXTS = {".flac", ".wav", ".aiff", ".aif", ".alac"}

_TITLE_KEYS = ("title", "TIT2", "\xa9nam")
_ARTIST_KEYS = ("artist", "TPE1", "\xa9ART")
_ALBUM_KEYS = ("album", "TALB", "\xa9alb")
_TRACK_KEYS = ("tracknumber", "TRCK", "trkn")
_ISRC_KEYS = ("isrc", "----:com.apple.iTunes:ISRC")
_MBID_KEYS = (
    "musicbrainz_trackid",
    "musicbrainz_recordingid",
    "----:com.apple.iTunes:MusicBrainz Track Id",
)
# Keys whose mere presence means embedded cover art.
_ART_KEYS = ("covr", "metadata_block_picture")

_TRACK_NUM_RE = re.compile(r"\s*(\d+)")


def _coerce_text(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace").strip()
    return str(value).strip()


def _unwrap(value):
    """Drop the frame wrapper and outer list so a scalar remains."""
    if hasattr(value, "text"):
        value = value.text
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    # MP4 ``trkn`` is a list of (number, total) tuples.
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return value


def _tag_value(tags, keys) -> str:
    """First non-empty value among *keys*, coerced to a plain string."""
    if tags is None:
        return ""
    for key in keys:
        try:
            value = tags.get(key)
        except Exception:
            continue
        if not value:
            continue
        text = _coerce_text(_unwrap(value))
        if text:
            return text
    return ""


def _tag_join(tags, keys) -> str:
    """Like ``_tag_value`` but joins a multi-value frame with ", "."""
    if tags is None:
        return ""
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
            parts = [p for p in (_coerce_text(v) for v in value) if p]
            if parts:
                return ", ".join(parts)
            continue
        text = _coerce_text(value)
        if text:
            return text
    return ""


def _track_number(tags) -> int:
    match = _TRACK_NUM_RE.match(_tag_value(tags, _TRACK_KEYS))
    return int(match.group(1)) if match else 0


def _has_art(audio) -> bool:
    tags = getattr(audio, "tags", None)
    if tags is not None:
        try:
            for key in tags.keys():
                name = str(key)
                if name.startswith("APIC") or name in _ART_KEYS:
                    return True
        except Exception:
            pass
    return bool(getattr(audio, "pictures", None))


def _is_lossless(audio, path: Path) -> bool:
    """True when the container/codec stores audio without lossy compression.

    FLAC decodes to a bare ``StreamInfo``; MP4 can hold either AAC (lossy) or
    ALAC (lossless), distinguished by the codec string. Anything else in
    ``AUDIO_EXTS`` (MP3, Vorbis, Opus) is lossy.
    """
    info = getattr(audio, "info", None)
    codec = (getattr(info, "codec", "") or "").lower()
    if codec.startswith("alac"):
        return True
    if type(info).__name__ == "StreamInfo":
        return True
    return path.suffix.lower() in _LOSSLESS_EXTS


def _identifiers(audio) -> tuple[str, str]:
    """Return (isrc, musicbrainz recording id) from any supported container."""
    tags = getattr(audio, "tags", None)
    isrc = _tag_value(tags, _ISRC_KEYS)
    mbid = _tag_value(tags, _MBID_KEYS)
    if tags is None:
        return isrc, mbid
    # ID3 stores these in TXXX (text) and UFID (binary) frames.
    try:
        for frame in tags.getall("TXXX"):
            desc = (
                getattr(frame, "desc", "") or getattr(frame, "description", "") or ""
            ).lower()
            text = getattr(frame, "text", None) or []
            value = str(text[0]) if text else ""
            if desc == "isrc" and value and not isrc:
                isrc = value
            elif "musicbrainz" in desc and "recording" in desc and value and not mbid:
                mbid = value
    except Exception:
        pass
    try:
        for frame in tags.getall("UFID"):
            owner = (getattr(frame, "owner", "") or "").lower()
            data = getattr(frame, "data", b"")
            if "musicbrainz.org" in owner and data and not mbid:
                mbid = data.decode("utf-8", "replace")
    except Exception:
        pass
    return isrc, mbid


def read_audio_tags(path: Path) -> dict:
    """Read the common fields from any supported audio file.

    Returns a dict with ``title``/``artist``/``album`` (str), ``track_num``
    (int), ``has_art``/``lossless`` (bool), ``duration_sec``/``bitrate_kbps``
    (float) and ``isrc``/``mbid`` (str). Missing fields are empty/zero; an
    unreadable or unsupported file yields an empty dict.
    """
    from mutagen import File as MutagenFile

    try:
        audio = MutagenFile(str(path))
    except Exception:
        return {}
    if audio is None:
        return {}

    tags = getattr(audio, "tags", None)
    info = getattr(audio, "info", None)
    raw_bitrate = getattr(info, "bitrate", 0) or 0
    isrc, mbid = _identifiers(audio)
    return {
        "title": _tag_value(tags, _TITLE_KEYS),
        "artist": _tag_join(tags, _ARTIST_KEYS),
        "album": _tag_value(tags, _ALBUM_KEYS),
        "track_num": _track_number(tags),
        "has_art": _has_art(audio),
        "lossless": _is_lossless(audio, path),
        "duration_sec": float(getattr(info, "length", 0.0) or 0.0),
        "bitrate_kbps": float(raw_bitrate) / 1000.0 if raw_bitrate else 0.0,
        "isrc": isrc,
        "mbid": mbid,
    }


def is_audio_part(path: Path) -> bool:
    """True for an ``<audio-ext>.part`` temp file (``song.flac.part``, …).

    A plain ``.part``, a ``.part`` on a non-audio extension, or a normal
    audio file never qualifies.
    """
    return path.suffix == ".part" and Path(path.stem).suffix.lower() in AUDIO_EXTS


@dataclass
class LibraryScan:
    """Result of one library walk: audio files, ``.part`` files, and tags."""

    audio: list[Path] = field(default_factory=list)
    parts: list[Path] = field(default_factory=list)
    tags: dict[Path, object] = field(default_factory=dict)


def scan_library(
    root: Path,
    *,
    read_tags: Callable[[Path], object] | None = None,
    audio: bool = True,
    parts: bool = True,
) -> LibraryScan:
    """Walk *root* exactly once, classifying every file by extension.

    Callers used to walk the tree once per supported extension (five walks);
    this does a single traversal and sorts the result. ``audio`` holds every
    supported audio file and ``parts`` every ``<audio-ext>.part`` temp file.

    When *read_tags* is given it is called once per audio file during the
    walk and its result kept in ``tags``, so no caller re-opens a file just
    to read its tags. Set *audio*/*parts* to False to skip collecting a
    class a caller doesn't need, so one shared walk stays cheap for all.
    """
    scan = LibraryScan()
    if not root.is_dir():
        return scan

    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            path = Path(dirpath) / name
            if audio and path.suffix.lower() in AUDIO_EXTS:
                if not path.is_file():
                    continue
                scan.audio.append(path)
                if read_tags is not None:
                    scan.tags[path] = read_tags(path)
            elif parts and is_audio_part(path):
                if path.is_file():
                    scan.parts.append(path)

    scan.audio.sort()
    scan.parts.sort()
    return scan
