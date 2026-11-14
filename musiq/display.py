import sys

from rich.console import Console
from rich.table import Table
from rich.progress import (
    Progress,
    ProgressColumn,
    SpinnerColumn,
    TextColumn,
    BarColumn,
    DownloadColumn,
    TransferSpeedColumn,
    TimeElapsedColumn,
)
from rich import box
from rich.filesize import decimal
from rich.markup import escape
from rich.text import Text

console = Console()
err_console = Console(file=sys.stderr)

# Global verbosity for the download pipeline. Off by default so normal runs
# stay to one line per track; ``--verbose`` turns the diagnostics back on.
_verbose = False


def set_verbose(enabled: bool) -> None:
    global _verbose
    _verbose = bool(enabled)


def vprint(*args, **kwargs) -> None:
    """``console.print`` for diagnostics that only ``--verbose`` shows."""
    if _verbose:
        console.print(*args, **kwargs)


def make_progress() -> Progress:
    return Progress(
        SpinnerColumn(),
        TextColumn("{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console,
    )


# Width of the bracketed download bar, shared by the live bar and the
# persistent result line so both look identical.
_DOWNLOAD_BAR_WIDTH = 24
_BAR_FILLED = "█"
_BAR_EMPTY = "░"


def _bordered_bar(
    ratio: float,
    width: int = _DOWNLOAD_BAR_WIDTH,
    *,
    finished: bool = False,
    failed: bool = False,
) -> Text:
    """A bracketed track that fills in, e.g. ``[████████░░░░░░░░]``.

    Rich's stock bar draws thin ``━`` glyphs with a background tint, which
    reads as a bare rule in many terminals. An explicit ``[....]`` box is
    legible even without background-color support.
    """
    ratio = min(1.0, max(0.0, ratio))
    width = max(1, width)
    filled = min(width, max(0, int(round(width * ratio))))
    empty = width - filled
    fill_style = "red" if failed else ("bar.finished" if finished else "bar.complete")
    text = Text()
    text.append("[", style="bar.back")
    if filled:
        text.append(_BAR_FILLED * filled, style=fill_style)
    if empty:
        text.append(_BAR_EMPTY * empty, style="bar.back")
    text.append("]", style="bar.back")
    return text


class BorderedBarColumn(ProgressColumn):
    """Live download bar rendered as a bracketed box that fills in."""

    def __init__(self, bar_width: int = _DOWNLOAD_BAR_WIDTH) -> None:
        self.bar_width = max(3, bar_width)
        super().__init__()

    def render(self, task) -> Text:
        width = self.bar_width
        if task.total is None:
            return self._pulse(width, task.get_time())
        ratio = task.completed / task.total if task.total else 0.0
        finished = task.completed >= task.total
        return _bordered_bar(ratio, width, finished=finished)

    def _pulse(self, width: int, now: float) -> Text:
        block = max(1, width // 5)
        span = max(1, width - block)
        offset = int(now * 12) % (span * 2)
        pos = min(offset if offset <= span else span * 2 - offset, width - block)
        text = Text()
        text.append("[", style="bar.back")
        text.append(_BAR_EMPTY * pos, style="bar.back")
        text.append(_BAR_FILLED * block, style="bar.pulse")
        text.append(_BAR_EMPTY * (width - block - pos), style="bar.back")
        text.append("]", style="bar.back")
        return text


def download_result_line(
    description: str,
    *,
    size: int = 0,
    total: int | None = None,
    speed_bps: float | None = None,
    failed: bool = False,
    bar_width: int = _DOWNLOAD_BAR_WIDTH,
) -> Text:
    """Persistent one-line result for a finished download.

    Mirrors the live bar (bracketed track + size + speed) so the final
    state stays on screen after the transient progress line is erased.
    """
    if total is None:
        total = size
    ratio = (size / total) if total else (0.0 if failed else 1.0)
    line = Text()
    line.append(f"{description} ")
    line.append_text(_bordered_bar(ratio, bar_width, finished=not failed, failed=failed))
    line.append(f"  {decimal(size)}", style="dim")
    if speed_bps:
        line.append(f"  {decimal(speed_bps)}/s", style="dim")
    return line


def make_download_progress() -> Progress:
    """Transient live bar for a download (bracketed track + size + speed)."""
    return Progress(
        TextColumn("{task.description}"),
        BorderedBarColumn(),
        DownloadColumn(),
        TransferSpeedColumn(),
        console=console,
        transient=True,
    )


def summary_table(results: list[dict]) -> Table:
    table = Table(box=box.ROUNDED, title="Download Summary")
    table.add_column("Status", style="bold")
    table.add_column("Title", style="cyan", no_wrap=True, overflow="ellipsis", max_width=30)
    table.add_column("Artist", style="magenta", no_wrap=True, overflow="ellipsis", max_width=23)
    table.add_column("Duration", style="white")

    status_icon = {"downloaded": "OK", "skipped": "SKIP", "failed": "FAIL"}

    for r in results:
        st = r.get("status", "?")
        color = {"downloaded": "green", "skipped": "yellow", "failed": "red"}.get(st, "white")
        d = r.get("duration", 0) or 0
        dur_str = f"{int(d // 60)}:{int(d % 60):02d}" if d else "--:--"
        table.add_row(
            f"[{color}]{status_icon.get(st, st)}[/{color}]",
            escape(str(r.get("title", "?"))),
            escape(str(r.get("artist", "?"))),
            dur_str,
        )
    return table


def stats_table(s: dict) -> Table:
    table = Table(box=box.ROUNDED, title="musiq Performance Report")
    table.add_column("Stage", style="bold cyan")
    table.add_column("Avg (ms)", justify="right")
    table.add_column("Min (ms)", justify="right")
    table.add_column("Max (ms)", justify="right")

    stages = [
        ("Spotify scrape", "avg_spotify", "min_spotify", "max_spotify"),
        ("iTunes lookup", "avg_itunes", "min_itunes", "max_itunes"),
        ("YT Music search", "avg_search", "min_search", "max_search"),
        ("Download + convert", "avg_download", "min_download", "max_download"),
        ("ID3 tagging", "avg_tag", "min_tag", "max_tag"),
        ("Total per track", "avg_total", "min_total", "max_total"),
    ]

    for label, avg_k, min_k, max_k in stages:
        avg = s.get(avg_k, 0)
        mn = s.get(min_k, 0)
        mx = s.get(max_k, 0)
        table.add_row(
            label,
            f"{avg:,.0f}",
            f"{mn:,.0f}",
            f"{mx:,.0f}",
        )

    total = s.get("ok", 0) + s.get("failed", 0) + s.get("skipped", 0)
    table.add_section()
    table.add_row(
        Text(f"Tracks downloaded: {s.get('ok', 0)}", style="green"),
        Text(f"Failed: {s.get('failed', 0)}", style="red"),
        Text(f"Skipped: {s.get('skipped', 0)}", style="yellow"),
        Text(f"Total: {total}", style="bold"),
    )
    table.add_row(
        f"Avg file size: {s.get('avg_filesize', 0) / 1000:.1f} MB" if s.get("avg_filesize") else "Avg file size: --",
        f"Success rate: {s.get('success_pct', 0):.0f}%",
        f"Slowest: {s.get('slowest_title', '--')}",
        f"Fastest: {s.get('fastest_title', '--')}",
    )
    return table
