import io
from pathlib import Path

import requests

from musiq.display import console

GENRE_MAP = {
    "Hip-Hop/Rap": "Hip-Hop",
    "R&B/Soul": "R&B",
    "Singer/Songwriter": "Folk",
    "Alternative/Indie": "Alternative",
    "Dance/Electronic": "Electronic",
    "Pop/Rock": "Rock",
}


def normalise_genre(genre: str) -> str:
    return GENRE_MAP.get(genre, genre)


def fetch_cover_image(cover_url: str) -> dict | None:
    """Download a cover URL into a dict usable as a rewrite_id3_tags image.

    Returns {'picture_type', 'image_data', 'mime_type', 'description'} or
    None if the image can't be fetched.
    """
    if not cover_url:
        return None
    try:
        resp = requests.get(cover_url, timeout=10)
        if resp.status_code != 200:
            return None
        return {
            "picture_type": 3,
            "image_data": resp.content,
            "mime_type": resp.headers.get("content-type", "image/jpeg"),
            "description": "",
        }
    except Exception:
        return None


def _load_id3(filepath: Path):
    """Load an MP3's ID3 tag, creating an empty one when the file has none.

    mutagen refuses to build a tag for a file with no ID3 header; musiq still
    needs to tag such a file (a freshly downloaded MP3 before its first write,
    or a bare-audio fixture), so an empty tag is returned in that case.
    Returns None when the file cannot be opened at all.
    """
    from mutagen.id3 import ID3, ID3NoHeaderError

    try:
        return ID3(str(filepath))
    except ID3NoHeaderError:
        return ID3()
    except OSError:
        return None


def _set_artist_frames(tag, artists) -> None:
    """Write TPE1 as a multi-value field (one frame, null-separated values)."""
    _write_text_frame(tag, "TPE1", artists)


def image_from_path(path: str | Path) -> dict | None:
    """Read a local image file into a dict usable as a rewrite_id3_tags image.

    Returns {'picture_type', 'image_data', 'mime_type', 'description'} or
    None if the file doesn't exist.
    """
    p = Path(path).expanduser()
    if not p.is_file():
        return None
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return {
        "picture_type": 3,
        "image_data": p.read_bytes(),
        "mime_type": mime,
        "description": "",
    }


def crop_to_square(image_data: bytes) -> bytes:
    """Center-crop an image to a square (shorter dimension) and re-encode JPEG.

    Album art is conventionally 1:1; YouTube thumbnails and screenshots are
    not. Keeps the middle of the frame, drops the excess on the longer axis.
    """
    from PIL import Image

    img = Image.open(io.BytesIO(image_data))
    img = img.convert("RGB")
    w, h = img.size
    s = min(w, h)
    left = (w - s) // 2
    top = (h - s) // 2
    img = img.crop((left, top, left + s, top + s))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=92)
    return out.getvalue()


def _audio_suffix(filepath: Path) -> str:
    """Container suffix, ignoring a trailing ``.part`` from an in-flight write."""
    name = filepath.name
    if name.endswith(".part"):
        name = name[: -len(".part")]
    return Path(name).suffix.lower()


def _year_value(year) -> list[str]:
    """Vorbis DATE only for a parseable year (mirrors the ID3 TDRC guard)."""
    if not year:
        return []
    try:
        int(year)
    except (TypeError, ValueError):
        return []
    return [str(year)]


def _write_flac_tags(filepath: Path, fields: dict[str, list[str]], images: list[dict]) -> None:
    """Replace a FLAC file's Vorbis comments and embedded pictures.

    FLAC cannot hold ID3 frames; the same logical tags live in Vorbis
    comments (lower-case keys, one value per artist) plus picture blocks.
    The read side is already format-agnostic (``audiofiles.read_tags``).
    """
    from mutagen.flac import FLAC, Picture

    tag = FLAC(str(filepath))
    for key in list(tag.keys()):
        del tag[key]
    tag.clear_pictures()
    for key, values in fields.items():
        cleaned = [str(v) for v in (values or []) if v not in ("", None)]
        if cleaned:
            tag[key] = cleaned
    for img in images or []:
        pic = Picture()
        pic.type = int(img.get("picture_type", 3))
        pic.mime = img.get("mime_type") or "image/jpeg"
        pic.desc = img.get("description") or ""
        pic.data = img["image_data"]
        tag.add_picture(pic)
    tag.save()


def tag_file(
    filepath: Path,
    title: str,
    artist: str,
    album: str,
    track_number: int,
    year: str,
    genre: str,
    cover_url: str | None = None,
    artists: list[str] | None = None,
    album_artist: str | None = None,
    composer: str | None = None,
) -> None:
    from mutagen.id3 import APIC, TALB, TCON, TDRC, TIT2, TRCK

    try:
        if _audio_suffix(filepath) == ".flac":
            img = fetch_cover_image(cover_url) if cover_url else None
            _write_flac_tags(
                filepath,
                {
                    "title": [_sanitize_tag_text(title)],
                    "artist": _split_multi_value(artists or artist),
                    "albumartist": _split_multi_value(album_artist or ""),
                    "album": [_sanitize_tag_text(album)],
                    "tracknumber": [str(track_number)],
                    "genre": [normalise_genre(genre)] if genre else [],
                    "date": _year_value(year),
                },
                [img] if img else [],
            )
            return

        tag = _load_id3(filepath)
        if tag is None:
            console.print(f"[yellow]⚠ Could not load {filepath} for tagging[/yellow]")
            return

        tag.add(TIT2(encoding=3, text=title))
        _set_artist_frames(tag, artists or artist)
        _write_text_frame(tag, "TPE2", album_artist or "")
        tag.add(TALB(encoding=3, text=album))
        tag.add(TRCK(encoding=3, text=str(track_number)))
        _write_text_frame(tag, "TCOM", composer or "")
        normalised = normalise_genre(genre) if genre else ""
        if normalised:
            tag.add(TCON(encoding=3, text=normalised))
        if year:
            try:
                int(year)
                tag.add(TDRC(encoding=3, text=str(year)))
            except (TypeError, ValueError):
                pass

        if cover_url:
            img = fetch_cover_image(cover_url)
            if img:
                tag.add(APIC(
                    encoding=3,
                    mime=img["mime_type"],
                    type=img["picture_type"],
                    desc=img.get("description", ""),
                    data=img["image_data"],
                ))

        tag.save(filepath)
    except Exception as exc:
        console.print(f"[yellow]⚠ Tagging warning: {exc}[/yellow]")
        raise


def _sanitize_tag_text(value: str) -> str:
    """Strip null bytes and other control characters from ID3-text-derived strings.

    ID3v2 text frames separate multiple values with a null byte, and some
    taggers (e.g. iTunes) pack several artists into one TPE1 frame. Whatever
    separator a file uses, a stray control character in tag-derived text would
    mangle displays and crash readline-based prompts (click.prompt rejects
    null bytes). Stripping control characters keeps tag-derived text safe to
    display and edit anywhere else in the pipeline too.
    """
    return "".join(ch for ch in str(value or "") if ch >= " " and ch != "\x7f").strip()


def _split_tag_values(text: str) -> list[str]:
    """Split a frame's text into its individual values.

    ID3v2 frames can carry several values in one frame, separated by a null
    byte, and external metadata sources (MusicBrainz, Last.fm, YouTube) pack
    collaborations as slash-separated or comma-space-separated names. Split
    on every separator, sanitize each part and drop blanks, so a TPE1 frame
    like ``"Drake\\x00Jhené Aiko"``, ``"Travis Scott/Kacy Hill"`` or
    ``"Drake, Jhené Aiko"`` all read back as separate names.
    """
    values: list[str] = []
    for piece in str(text or "").split("\x00"):
        for token in piece.split(", "):
            for part in token.split("/"):
                clean = _sanitize_tag_text(part)
                if clean:
                    values.append(clean)
    return values


def _flatten(values) -> list[str]:
    """Split each raw on-disk value into its individual sanitized names."""
    out: list[str] = []
    for value in values or []:
        out.extend(_split_tag_values(value))
    return out


def read_id3_tags(filepath: Path) -> dict:
    """Read all ID3 tags from an MP3 file and return them as a dict."""
    from musiq.audiofiles import read_tags

    core = read_tags(filepath)
    if not core or not core.get("has_tags"):
        return {}

    artists = _flatten(core["artist_values"])
    album_artists = _flatten(core["album_artist_values"])
    composers = _flatten(core["composer_values"])
    # True when the on-disk TPE1 still packs a collaboration into a single
    # slash-separated literal (a flattened download). The read splits it for
    # display, but the file itself needs a rewrite to register separate
    # artists in players — retag uses this to force a repair write even when
    # the proposed metadata is otherwise unchanged.
    tags: dict = {
        "title": _sanitize_tag_text(core["title"]),
        "artist": ", ".join(artists),
        "artists": artists,
        "album_artist": ", ".join(album_artists),
        "album": _sanitize_tag_text(core["album"]),
        "track_num": core["track_num"],
        "disc_num": core["disc_num"],
        "genre": _sanitize_tag_text(core["genre"]),
        "composer": ", ".join(composers),
        "year": core["year"],
        "images": core["images"],
        "artist_repair": any("/" in (t or "") for t in core["artist_values"]),
    }

    if core.get("other_frames"):
        tags["other_frames"] = core["other_frames"]

    return tags


def _split_multi_value(value) -> list[str]:
    """Normalise a string or list of strings into individual multi-values.

    Accepts either layout the pipeline produces: a structured list, a single
    null-separated frame (the ID3v2 convention spotdl/mutagen write), or a
    comma-space/slash-joined display string (what ``read_id3_tags`` and the
    iTunes/MusicBrainz/Last.fm sources return). Splits on every separator so
    a multi-artist value can never be re-serialized as one literal string,
    and any value that was flattened into a joined literal on disk gets split
    back out on the next write.
    """
    if value is None:
        return []
    items = value if isinstance(value, (list, tuple)) else [value]
    out: list[str] = []
    for item in items:
        if item is None:
            continue
        out.extend(_split_tag_values(item))
    return out


def _write_text_frame(tag, frame_id: str, values) -> None:
    """Write a multi-value-capable text frame (TPE1/TPE2/TCOM).

    Stores the values null-separated inside a single frame — the same
    on-disk layout spotdl/mutagen and the download pipeline produce, and the
    one NaviBeat already renders as separate artist chips. Removes the frame
    entirely when there are no values.
    """
    from mutagen.id3 import TCOM, TPE1, TPE2

    classes = {"TPE1": TPE1, "TPE2": TPE2, "TCOM": TCOM}
    tag.pop(frame_id, None)
    values = _split_multi_value(values)
    if values:
        tag.add(classes[frame_id](encoding=3, text=values))


def rewrite_id3_tags(filepath: Path, tags: dict) -> None:
    """Reapply a previously-read set of ID3 tags to an MP3 file.

    Nukes the entire existing tag first so nothing from a prior
    embed (e.g. yt-dlp metadata) survives, then writes only the
    fields from *tags*.
    """
    from mutagen.id3 import APIC, TALB, TCON, TDRC, TIT2, TPOS, TRCK

    try:
        if _audio_suffix(filepath) == ".flac":
            _write_flac_tags(
                filepath,
                {
                    "title": [_sanitize_tag_text(tags.get("title", ""))],
                    "artist": _split_multi_value(
                        tags.get("artists") or tags.get("artist", "")
                    ),
                    "albumartist": _split_multi_value(tags.get("album_artist", "")),
                    "album": [_sanitize_tag_text(tags.get("album", ""))],
                    "tracknumber": [str(tags.get("track_num", 0))],
                    "discnumber": [str(tags["disc_num"])] if tags.get("disc_num") else [],
                    "genre": [tags["genre"]] if tags.get("genre") else [],
                    "date": _year_value(tags.get("year", "")),
                    "composer": _split_multi_value(tags.get("composer", "")),
                },
                tags.get("images", []),
            )
            return

        tag = _load_id3(filepath)
        if tag is None:
            console.print(f"[yellow]⚠ Could not load {filepath} for tagging[/yellow]")
            return

        # Wipe the tag completely — drop every frame so leftover
        # metadata from yt-dlp (or anything else) cannot linger.
        tag.clear()

        tag.add(TIT2(encoding=3, text=tags.get("title", "")))
        _set_artist_frames(tag, tags.get("artists") or tags.get("artist", ""))
        _write_text_frame(tag, "TPE2", tags.get("album_artist", ""))
        tag.add(TALB(encoding=3, text=tags.get("album", "")))
        tag.add(TRCK(encoding=3, text=str(tags.get("track_num", 0))))
        disc_num = tags.get("disc_num", 0)
        if disc_num:
            tag.add(TPOS(encoding=3, text=str(disc_num)))
        genre = tags.get("genre", "")
        if genre:
            tag.add(TCON(encoding=3, text=genre))
        _write_text_frame(tag, "TCOM", tags.get("composer", ""))
        year = tags.get("year", "")
        if year:
            try:
                int(year)
                tag.add(TDRC(encoding=3, text=str(year)))
            except (TypeError, ValueError):
                pass

        for img in tags.get("images", []):
            tag.add(APIC(
                encoding=3,
                mime=img["mime_type"],
                type=img["picture_type"],
                desc=img.get("description", ""),
                data=img["image_data"],
            ))

        tag.save(filepath)
    except Exception as exc:
        console.print(f"[yellow]⚠ Tag rewrite warning: {exc}[/yellow]")
        raise
