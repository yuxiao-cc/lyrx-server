"""
Netease YRC Word-by-Word Parser.
Format: [startTime,duration](start,dur,0)text(start,dur,0)text...
"""

import re
from typing import List

from ..models import LyricLine, LyricSyllable

_LINE_RE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
_SYLLABLE_RE = re.compile(r"\((\d+),(\d+),\d+\)([^(\[]*)")


def parse_yrc(yrc_text: str) -> List[LyricLine]:
    """Parse Netease YRC format lyrics into word-by-word LyricLine list."""
    if not yrc_text:
        return []

    result: List[LyricLine] = []

    for raw_line in re.split(r"\r\n|\n|\r", yrc_text):
        line_str = raw_line.strip()
        if not line_str or line_str.startswith("{"):
            continue

        line_match = _LINE_RE.match(line_str)
        if not line_match:
            continue

        start_time = int(line_match.group(1))
        duration = int(line_match.group(2))
        syllables_str = line_match.group(3)

        syllables: List[LyricSyllable] = []
        plain_parts: List[str] = []

        for syl_match in _SYLLABLE_RE.finditer(syllables_str):
            syl_start = int(syl_match.group(1))
            syl_dur = int(syl_match.group(2))
            syl_text = syl_match.group(3)
            syllables.append(
                LyricSyllable(
                    start_time=syl_start,
                    duration=syl_dur,
                    text=syl_text,
                )
            )
            plain_parts.append(syl_text)

        if syllables:
            result.append(
                LyricLine(
                    start_time=start_time,
                    duration=duration,
                    plain_text="".join(plain_parts),
                    syllables=syllables,
                )
            )

    return result
