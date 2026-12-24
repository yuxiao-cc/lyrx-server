"""
Standard LRC Parser.
Supports [mm:ss], [mm:ss.xx], [mm:ss.xxx] and multiple timestamps per line.
"""

import re
from typing import Dict, List

from ..models import LyricLine

_TIMESTAMP_RE = re.compile(r"\[(\d{1,3}):(\d{2})(?:[\.:](\d{1,3}))?\]")


def _parse_ms(frac: str | None) -> int:
    if not frac:
        return 0
    if len(frac) == 1:
        return int(frac) * 100
    if len(frac) == 2:
        return int(frac) * 10
    return int(frac)


def parse_lrc(lrc_text: str) -> List[LyricLine]:
    """Parse standard LRC text into time-sorted LyricLine objects."""
    if not lrc_text:
        return []

    time_map: Dict[int, str] = {}

    for raw_line in re.split(r"\r\n|\n|\r", lrc_text):
        line = raw_line.strip()
        if not line:
            continue

        matches = list(_TIMESTAMP_RE.finditer(line))
        if not matches:
            continue

        # Extract text after the last timestamp tag on this line
        text = _TIMESTAMP_RE.sub("", line).strip()
        if not text:
            continue

        for match in matches:
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            milliseconds = _parse_ms(match.group(3))
            timestamp = (minutes * 60 + seconds) * 1000 + milliseconds
            time_map[timestamp] = text

    result = [
        LyricLine(start_time=ts, duration=0, plain_text=time_map[ts])
        for ts in sorted(time_map.keys())
    ]

    for i in range(len(result) - 1):
        result[i].duration = max(0, result[i + 1].start_time - result[i].start_time)

    if result:
        result[-1].duration = 5000

    return result
