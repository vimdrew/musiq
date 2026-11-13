"""Shared configuration resolution.

The output (music library) location is resolved in one place so it only has
to be set once. It can live in the repo-local ``.env`` file (``MUSIC_DIR=...``,
the file to edit to move your library), in ``~/.musiq/config`` alongside the
Spotify/Navidrome/Last.fm credentials, or in a ``MUSIC_DIR`` environment
variable.

Priority: environment variable → repo ``.env`` → ``~/.musiq/config`` →
``~/Music``.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

# musiq/config.py -> musiq/ -> <repo root>
_REPO_ROOT = Path(__file__).resolve().parent.parent
_REPO_ENV = _REPO_ROOT / ".env"
_USER_CONFIG = Path.home() / ".musiq" / "config"

# The user config holds credentials (Spotify refresh token, Navidrome
# password), so it is always created/kept private to the owner.
_USER_CONFIG_MODE = 0o600

DEFAULT_MUSIC_DIR = "~/Music"

# Parsed KEY=VALUE files, cached by path and mtime so per-track lookups
# don't re-read the file from disk.
_cache: dict[Path, tuple[float, dict[str, str]]] = {}


def _parse(path: Path) -> dict[str, str]:
    """Parse a ``KEY=VALUE`` file, ignoring blanks and ``#`` comments."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}

    cached = _cache.get(path)
    if cached is not None and cached[0] == mtime:
        return cached[1]

    cfg: dict[str, str] = {}
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            cfg[key.strip()] = value.strip().strip("'\"")
    except OSError:
        return {}

    _cache[path] = (mtime, cfg)
    return cfg


def user_config_path() -> Path:
    """Path to the per-user credentials file (``~/.musiq/config``)."""
    return _USER_CONFIG


def user_config() -> dict[str, str]:
    """All ``KEY=VALUE`` pairs from ``~/.musiq/config`` (the credentials file)."""
    _harden_user_config()
    return _parse(_USER_CONFIG)


def set_user_config(key: str, value: str) -> None:
    """Set a single ``KEY=value`` in ``~/.musiq/config``, preserving other lines."""
    update_user_config({key: value})


def update_user_config(values: dict[str, str]) -> None:
    """Set several ``KEY=value`` pairs in ``~/.musiq/config`` in one atomic write.

    The file is written to a sibling temp file that is created mode 0600
    from the start and then ``os.replace``d into place, so there is never
    a window where the credentials are world-readable, and an interrupted
    write cannot truncate the existing file.
    """
    path = _USER_CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = []
    if path.is_file():
        try:
            lines = path.read_text().splitlines()
        except OSError:
            lines = []

    remaining = dict(values)
    new_lines: list[str] = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else None
        if key in remaining:
            new_lines.append(f"{key}={remaining.pop(key)}")
        else:
            new_lines.append(line)
    for key, value in remaining.items():
        new_lines.append(f"{key}={value}")

    _atomic_write_private(path, "\n".join(new_lines) + "\n")
    _cache.pop(path, None)


def _atomic_write_private(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` atomically, mode 0600 from creation."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _USER_CONFIG_MODE)
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _harden_user_config() -> None:
    """Tighten an existing ``~/.musiq/config`` to mode 0600."""
    try:
        if _USER_CONFIG.is_file():
            os.chmod(_USER_CONFIG, _USER_CONFIG_MODE)
    except OSError:
        pass


def get(key: str, default: str | None = None) -> str | None:
    """Look up a setting: env var, then repo ``.env``, then ``~/.musiq/config``."""
    value = os.environ.get(key)
    if value:
        return value
    _harden_user_config()
    for path in (_REPO_ENV, _USER_CONFIG):
        value = _parse(path).get(key)
        if value:
            return value
    return default


def music_dir() -> Path:
    """Resolve the output music library directory.

    ``~`` is expanded against ``Path.home()`` (rather than
    ``os.path.expanduser``) so callers and tests that patch ``Path.home``
    stay consistent.
    """
    raw = (get("MUSIC_DIR") or DEFAULT_MUSIC_DIR).strip()
    if raw == "~":
        return Path.home()
    if raw.startswith("~/"):
        return Path.home() / raw[2:]
    return Path(raw)
