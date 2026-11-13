import re
from difflib import SequenceMatcher

_TRACK_PREFIX_RE = re.compile(r"^\d{1,3}\s*-\s+")


def strip_track_prefix(stem: str) -> str:
    """Remove a leading ``"NN - "`` track-number prefix from a filename stem."""
    return _TRACK_PREFIX_RE.sub("", stem, count=1)


def artist_match(expected: str, returned: str) -> float:
    expected = expected.lower().strip()
    returned = returned.lower().strip()
    if expected == returned:
        return 1.0
    if expected in returned or returned in expected:
        return 0.9
    return SequenceMatcher(None, expected, returned).ratio()
