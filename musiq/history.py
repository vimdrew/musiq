import sqlite3
import threading
from pathlib import Path

from musiq.utils import strip_track_prefix

DB_DIR = Path.home() / ".musiq"
DB_PATH = DB_DIR / "history.db"

_lock = threading.Lock()


def get_conn() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS downloads (
            spotify_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            artist TEXT NOT NULL,
            album TEXT,
            file_path TEXT,
            downloaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS perf_log (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            spotify_id      TEXT,
            title           TEXT,
            artist          TEXT,
            ts              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            t_spotify_ms    INTEGER,
            t_itunes_ms     INTEGER,
            t_search_ms     INTEGER,
            t_download_ms   INTEGER,
            t_tag_ms        INTEGER,
            t_total_ms      INTEGER,
            filesize_kb     INTEGER,
            bitrate_kbps    INTEGER,
            source          TEXT,
            status          TEXT
        )
    """)
    conn.commit()
    return conn


def track_exists(spotify_id: str) -> bool:
    fp = get_file_path(spotify_id)
    return bool(fp and Path(fp).exists())


def get_file_path(spotify_id: str) -> str | None:
    """Return the stored file_path for a spotify_id, or None if no row exists."""
    with _lock:
        conn = get_conn()
        cur = conn.execute(
            "SELECT file_path FROM downloads WHERE spotify_id = ?", (spotify_id,)
        )
        row = cur.fetchone()
        conn.close()
    if row is None:
        return None
    return row[0]


def get_download(spotify_id: str) -> dict | None:
    """Return the full history row for a spotify_id, or None if absent.

    Unlike track_exists this does not check whether the file still exists
    on disk — the DB row is the authoritative 'have we imported this'
    signal, so re-import dedupe is history-first.
    """
    with _lock:
        conn = get_conn()
        cur = conn.execute(
            "SELECT spotify_id, title, artist, album, file_path, downloaded_at "
            "FROM downloads WHERE spotify_id = ?",
            (spotify_id,),
        )
        row = cur.fetchone()
        conn.close()
    if row is None:
        return None
    return {
        "spotify_id": row[0],
        "title": row[1],
        "artist": row[2],
        "album": row[3],
        "file_path": row[4],
        "downloaded_at": row[5],
    }


def add_download(spotify_id: str, title: str, artist: str, album: str | None, file_path: str | None):
    with _lock:
        conn = get_conn()
        conn.execute(
            """INSERT INTO downloads (spotify_id, title, artist, album, file_path, downloaded_at)
               VALUES (?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(spotify_id) DO UPDATE SET
                 title=excluded.title,
                 artist=excluded.artist,
                 album=excluded.album,
                 file_path=excluded.file_path,
                 downloaded_at=excluded.downloaded_at""",
            (spotify_id, title, artist, album, file_path),
        )
        conn.commit()
        conn.close()


def insert_perf(rec):
    with _lock:
        conn = get_conn()
        conn.execute(
            "INSERT INTO perf_log "
            "(spotify_id, title, artist, t_spotify_ms, t_itunes_ms, "
            "t_search_ms, t_download_ms, t_tag_ms, t_total_ms, "
            "filesize_kb, bitrate_kbps, source, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rec.spotify_id, rec.title, rec.artist,
                rec.t_spotify_ms, rec.t_itunes_ms,
                rec.t_search_ms, rec.t_download_ms, rec.t_tag_ms,
                rec.t_total_ms, rec.filesize_kb, rec.bitrate_kbps,
                rec.source, rec.status,
            ),
        )
        conn.commit()
        conn.close()


def get_all_downloads():
    conn = get_conn()
    cur = conn.execute(
        "SELECT spotify_id, title, artist, album, file_path, downloaded_at "
        "FROM downloads ORDER BY downloaded_at DESC"
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def _get_all_downloads_with_rowid():
    """Like ``get_all_downloads`` but prefixes each row with its SQLite rowid.

    ``prune_history`` needs a stable per-row handle to delete a row even when
    its ``file_path`` is NULL/empty (which path-based deletion can't match).
    """
    conn = get_conn()
    cur = conn.execute(
        "SELECT rowid, spotify_id, title, artist, album, file_path, downloaded_at "
        "FROM downloads ORDER BY downloaded_at DESC"
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def update_file_path(old_path: str, new_path: str) -> int:
    """Repoint history rows from old_path to new_path, returning rows changed.

    Used when a file is renamed on disk (e.g. ``musiq rename-files``) so the
    history keeps resolving to the file that actually exists.
    """
    with _lock:
        conn = get_conn()
        cur = conn.execute(
            "UPDATE downloads SET file_path = ? WHERE file_path = ?",
            (new_path, old_path),
        )
        conn.commit()
        conn.close()
    return cur.rowcount


def remove_download_by_path(file_path: str) -> int:
    """Delete history rows whose file_path matches, returning rows deleted."""
    with _lock:
        conn = get_conn()
        cur = conn.execute("DELETE FROM downloads WHERE file_path = ?", (file_path,))
        conn.commit()
        conn.close()
    return cur.rowcount


def remove_download_by_rowid(rowid: int) -> int:
    """Delete a history row by its SQLite rowid, returning rows deleted.

    Unlike ``remove_download_by_path`` this works for rows whose ``file_path``
    is NULL/empty, which is why ``prune_history`` deletes by rowid.
    """
    with _lock:
        conn = get_conn()
        cur = conn.execute("DELETE FROM downloads WHERE rowid = ?", (rowid,))
        conn.commit()
        conn.close()
    return cur.rowcount


def _same_artist_candidates(path: Path, by_name: dict[str, list[Path]]) -> list[Path]:
    """Files named like *path* under the same artist folder as *path*.

    The library layout is ``<music_dir>/<artist>/<album>/<file>``. A missing
    row can move between album folders of the same artist, but a same-named
    file under a different artist is a different track, so it is not a
    candidate for repointing.
    """
    artist_folder = path.parent.parent
    return [p for p in by_name.get(path.name, []) if p.parent.parent == artist_folder]


def _resolve_moved(
    path: Path, by_name: dict[str, list[Path]]
) -> tuple[Path | None, list[Path]]:
    """Find where a missing *path*'s file moved to.

    Two recovery rules, in order:
    1. the same file in the same folder with a leading ``NN - `` track
       prefix stripped from its name (deterministic: exactly one target);
    2. a file with the same name under the same artist folder, but only
       when exactly one such candidate exists.

    Returns ``(new_path, candidates)``. When rule 1 matches, ``new_path`` is
    the file and ``candidates`` is empty. Otherwise ``new_path`` is None and
    ``candidates`` holds the same-name files under the artist folder; the
    caller treats 2+ candidates as ambiguous and 0 as missing.
    """
    stripped = strip_track_prefix(path.stem)
    if stripped != path.stem:
        candidate = path.with_name(stripped + path.suffix)
        if candidate.is_file():
            return candidate, []
    candidates = _same_artist_candidates(path, by_name)
    if len(candidates) == 1:
        return candidates[0], []
    return None, candidates


def prune_history(music_dir: Path, *, apply: bool = False) -> dict:
    """Reconcile downloads rows against the files actually on disk.

    Every row whose ``file_path`` no longer exists is first offered a
    repoint (see ``_resolve_moved``). A row is left alone when 2+ same-name
    candidates exist under its artist folder (ambiguous); only rows with no
    recoverable file are treated as missing. Nothing is written unless
    *apply* is True.

    Returns ``{"total", "repointed", "missing", "ambiguous"}`` where
    ``repointed`` is a list of ``(spotify_id, old_path, new_path)``,
    ``missing`` is a list of ``(spotify_id, file_path)`` and ``ambiguous``
    is a list of ``(spotify_id, file_path, candidate_paths)``.
    """
    rows = _get_all_downloads_with_rowid()

    by_name: dict[str, list[Path]] = {}
    if music_dir.is_dir():
        for p in sorted(music_dir.rglob("*")):
            if p.is_file():
                by_name.setdefault(p.name, []).append(p)

    repointed: list[tuple[str, str, str]] = []
    missing: list[tuple[str, str]] = []
    missing_rowids: list[int] = []
    ambiguous: list[tuple[str, str, list[str]]] = []
    for rowid, sid, _title, _artist, _album, fp, _ts in rows:
        if not fp:
            missing.append((sid, fp or ""))
            missing_rowids.append(rowid)
            continue
        path = Path(fp)
        if path.exists():
            continue
        new, candidates = _resolve_moved(path, by_name)
        if new is not None:
            repointed.append((sid, fp, str(new)))
        elif candidates:
            ambiguous.append((sid, fp, [str(c) for c in candidates]))
        else:
            missing.append((sid, fp))
            missing_rowids.append(rowid)

    if apply:
        for _sid, old, new in repointed:
            update_file_path(old, new)
        # Delete by rowid, not path: a row whose file_path is NULL/empty can
        # never be matched by a path-based DELETE.
        for rowid in missing_rowids:
            remove_download_by_rowid(rowid)
        # Ambiguous rows are deliberately left untouched: 2+ same-name files
        # under the artist folder mean we cannot tell which one is this row.

    return {
        "total": len(rows),
        "repointed": repointed,
        "missing": missing,
        "ambiguous": ambiguous,
    }


def clear_downloads():
    with _lock:
        conn = get_conn()
        conn.execute("DELETE FROM downloads")
        conn.execute("DELETE FROM perf_log")
        conn.commit()
        conn.close()


def get_stats():
    conn = get_conn()
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_perf_log_t_total ON perf_log(t_total_ms)"
    )
    cur = conn.execute("""
        SELECT
            COUNT(*) FILTER (WHERE status = 'ok') AS ok_count,
            COUNT(*) FILTER (WHERE status = 'failed') AS fail_count,
            COUNT(*) FILTER (WHERE status = 'skipped') AS skip_count,
            AVG(t_spotify_ms) AS avg_spotify,
            AVG(t_itunes_ms) AS avg_itunes,
            AVG(t_search_ms) AS avg_search,
            AVG(t_download_ms) AS avg_download,
            AVG(t_tag_ms) AS avg_tag,
            AVG(t_total_ms) AS avg_total,
            MIN(t_total_ms) AS min_total,
            MAX(t_total_ms) AS max_total,
            AVG(filesize_kb) AS avg_filesize,
            AVG(bitrate_kbps) AS avg_bitrate,
            MIN(t_spotify_ms) AS min_spotify,
            MAX(t_spotify_ms) AS max_spotify,
            MIN(t_itunes_ms) AS min_itunes,
            MAX(t_itunes_ms) AS max_itunes,
            MIN(t_search_ms) AS min_search,
            MAX(t_search_ms) AS max_search,
            MIN(t_download_ms) AS min_download,
            MAX(t_download_ms) AS max_download,
            MIN(t_tag_ms) AS min_tag,
            MAX(t_tag_ms) AS max_tag,
            CASE COUNT(*) WHEN 0 THEN 0 ELSE
                CAST(SUM(CASE WHEN status = 'ok' THEN 1 ELSE 0 END) AS REAL) / COUNT(*) * 100
            END AS success_pct
        FROM perf_log
    """)
    row = cur.fetchone()

    slowest_title = ""
    fastest_title = ""
    cur = conn.execute(
        "SELECT title, t_total_ms FROM perf_log WHERE status = 'ok' "
        "ORDER BY t_total_ms DESC LIMIT 1"
    )
    r = cur.fetchone()
    if r:
        slowest_title = r[0]
    cur = conn.execute(
        "SELECT title, t_total_ms FROM perf_log WHERE status = 'ok' "
        "ORDER BY t_total_ms ASC LIMIT 1"
    )
    r = cur.fetchone()
    if r:
        fastest_title = r[0]
    conn.close()

    return {
        "ok": row[0], "failed": row[1], "skipped": row[2],
        "avg_spotify": row[3] or 0, "avg_itunes": row[4] or 0,
        "avg_search": row[5] or 0, "avg_download": row[6] or 0,
        "avg_tag": row[7] or 0, "avg_total": row[8] or 0,
        "min_total": row[9] or 0, "max_total": row[10] or 0,
        "avg_filesize": row[11] or 0, "avg_bitrate": row[12] or 0,
        "min_spotify": row[13] or 0, "max_spotify": row[14] or 0,
        "min_itunes": row[15] or 0, "max_itunes": row[16] or 0,
        "min_search": row[17] or 0, "max_search": row[18] or 0,
        "min_download": row[19] or 0, "max_download": row[20] or 0,
        "min_tag": row[21] or 0, "max_tag": row[22] or 0,
        "success_pct": row[23] or 0,
        "slowest_title": slowest_title,
        "fastest_title": fastest_title,
    }
