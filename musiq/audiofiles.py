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
_ALBUM_ARTIST_KEYS = ("TPE2", "albumartist", "album artist", "aART")
_ALBUM_KEYS = ("album", "TALB", "\xa9alb")
_TRACK_KEYS = ("tracknumber", "TRCK", "trkn")
_DISC_KEYS = ("TPOS", "discnumber", "disk")
_GENRE_KEYS = ("TCON", "genre", "\xa9gen")
_YEAR_KEYS = ("TDRC", "date", "year", "\xa9day")
_COMPOSER_KEYS = ("TCOM", "composer", "\xa9wrt")
_ISRC_KEYS = ("isrc", "----:com.apple.iTunes:ISRC")
_MBID_KEYS = (
    "musicbrainz_trackid",
    "musicbrainz_recordingid",
    "----:com.apple.iTunes:MusicBrainz Track Id",
)
# Keys whose mere presence means embedded cover art.
_ART_KEYS = ("covr", "metadata_block_picture")

# Frames a full read accounts for; everything else is surfaced as "other".
_KNOWN_FRAMES = frozenset(
    {"TIT2", "TPE1", "TPE2", "TALB", "TRCK", "TPOS", "TCON", "TDRC", "TCOM"}
)

_TRACK_NUM_RE = re.compile(r"\s*(\d+)")
_YEAR_RE = re.compile(r"\d{4}")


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


def _raw_values(tags, keys) -> list[str]:
    """Every value of the first present key, as the container stores it.

    Format-split only: an ID3 text frame's null-separated values, an MP4
    atom's list, or a Vorbis comment's list. No heuristic comma/slash
    splitting here — that is a musiq repair concern applied by the caller.
    """
    if tags is None:
        return []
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
            out: list[str] = []
            for item in value:
                # MP4 ``trkn``/``disk`` are lists of (number, total) tuples.
                if isinstance(item, (list, tuple)):
                    item = item[0] if item else ""
                text = _coerce_text(item)
                if text:
                    out.append(text)
            if out:
                return out
            continue
        text = _coerce_text(value)
        if text:
            return [text]
    return []


def _first(values: list[str]) -> str:
    return values[0] if values else ""


def _track_number(tags) -> int:
    match = _TRACK_NUM_RE.match(_tag_value(tags, _TRACK_KEYS))
    return int(match.group(1)) if match else 0


def _disc_number(tags) -> int:
    match = _TRACK_NUM_RE.match(_tag_value(tags, _DISC_KEYS))
    return int(match.group(1)) if match else 0


def _year(tags) -> str:
    values = _raw_values(tags, _YEAR_KEYS)
    if not values:
        return ""
    match = _YEAR_RE.search(values[0])
    return match.group(0) if match else ""


def _has_art(audio, tags) -> bool:
    if tags is not None:
        try:
            for key in tags.keys():
                name = str(key)
                if name.startswith("APIC") or name in _ART_KEYS:
                    return True
        except Exception:
            pass
    return bool(getattr(audio, "pictures", None))


def _read_images(audio, tags) -> list[dict]:
    """Embedded cover art from an ID3 (APIC) or Vorbis (FLAC picture) tag."""
    images: list[dict] = []
    if tags is not None and hasattr(tags, "getall"):
        try:
            for frame in tags.getall("APIC"):
                images.append({
                    "description": getattr(frame, "desc", "") or "",
                    "image_data": frame.data,
                    "mime_type": getattr(frame, "mime", "") or "image/jpeg",
                    "picture_type": int(getattr(frame, "type", 3)),
                })
        except Exception:
            pass
    for pic in getattr(audio, "pictures", None) or []:
        images.append({
            "description": getattr(pic, "desc", "") or "",
            "image_data": pic.data,
            "mime_type": getattr(pic, "mime", "") or "image/jpeg",
            "picture_type": int(getattr(pic, "type", 3)),
        })
    return images


def _other_frames(tags) -> list[str]:
    """ID3 frame IDs a full read does not otherwise account for."""
    if tags is None or not hasattr(tags, "getall"):
        return []
    try:
        keys = list(tags.keys())
    except Exception:
        return []
    return [
        name
        for key in keys
        if not (name := str(key)).startswith("APIC") and name not in _KNOWN_FRAMES
    ]


def _read_id3_only(path: Path):
    """The ID3 tag of an MP3 whose audio frames mutagen can't parse.

    Some fixtures and truncated downloads are a bare ID3 tag with no (or
    unreadable) MPEG frames; ``mutagen.File`` refuses them, but the tag is
    still readable directly. Returns None when there is no ID3 tag.
    """
    from mutagen.id3 import ID3

    try:
        return ID3(str(path))
    except Exception:
        return None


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


def _identifiers(tags) -> tuple[str, str]:
    """Return (isrc, musicbrainz recording id) from any supported container."""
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


def read_tags(path: Path) -> dict:
    """Read every logical tag field from any supported audio file.

    The single mutagen-backed read shared by ``tagger.read_id3_tags``,
    ``read_audio_tags`` and ``folders._read_id3_tags``. Multi-value fields
    are returned raw (``artist_values``/``album_artist_values``/
    ``composer_values``) so each caller can format them its own way; the
    scalar fields are already format-normalised. Returns ``{}`` when the
    file cannot be opened at all. ``has_tags`` is False when the file is
    audio but carries no tag.
    """
    from mutagen import File as MutagenFile

    audio = None
    try:
        audio = MutagenFile(str(path))
    except Exception:
        audio = None
    tags = getattr(audio, "tags", None) if audio is not None else None
    if tags is None:
        # MP3s whose audio frames mutagen can't parse (tag-only fixtures,
        # truncated downloads) still carry an ID3 tag worth reading.
        id3 = _read_id3_only(path)
        if id3 is not None:
            tags = id3
            audio = None
    if audio is None and tags is None:
        return {}

    info = getattr(audio, "info", None)
    raw_bitrate = getattr(info, "bitrate", 0) or 0
    images = _read_images(audio, tags)
    isrc, mbid = _identifiers(tags)
    return {
        "title": _coerce_text(_first(_raw_values(tags, _TITLE_KEYS))),
        "album": _coerce_text(_first(_raw_values(tags, _ALBUM_KEYS))),
        "genre": _coerce_text(_first(_raw_values(tags, _GENRE_KEYS))),
        "year": _year(tags),
        "track_num": _track_number(tags),
        "disc_num": _disc_number(tags),
        "artist_values": _raw_values(tags, _ARTIST_KEYS),
        "album_artist_values": _raw_values(tags, _ALBUM_ARTIST_KEYS),
        "composer_values": _raw_values(tags, _COMPOSER_KEYS),
        "images": images,
        "has_art": bool(images) or _has_art(audio, tags),
        "lossless": _is_lossless(audio, path) if audio is not None else False,
        "duration_sec": float(getattr(info, "length", 0.0) or 0.0) if info else 0.0,
        "bitrate_kbps": float(raw_bitrate) / 1000.0 if raw_bitrate else 0.0,
        "isrc": isrc,
        "mbid": mbid,
        "has_tags": tags is not None,
        "other_frames": _other_frames(tags),
    }


def read_audio_tags(path: Path) -> dict:
    """Read the common fields from any supported audio file.

    Returns a dict with ``title``/``artist``/``album`` (str), ``track_num``
    (int), ``has_art``/``lossless`` (bool), ``duration_sec``/``bitrate_kbps``
    (float) and ``isrc``/``mbid`` (str). Missing fields are empty/zero; an
    unreadable or unsupported file yields an empty dict.
    """
    core = read_tags(path)
    if not core:
        return {}
    return {
        "title": core["title"],
        "artist": ", ".join(core["artist_values"]),
        "album": core["album"],
        "track_num": core["track_num"],
        "has_art": core["has_art"],
        "lossless": core["lossless"],
        "duration_sec": core["duration_sec"],
        "bitrate_kbps": core["bitrate_kbps"],
        "isrc": core["isrc"],
        "mbid": core["mbid"],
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
