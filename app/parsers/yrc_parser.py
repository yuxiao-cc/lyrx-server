"""
YRC Parser
Ported from the original C++ yrc_parser.cpp implementation.

Parses Netease YRC format (word-by-word lyrics):
[startTime,duration](start,dur,0)text(start,dur,0)text...

Example:
[420,4440](420,1320,0)Lately(1740,570,0)I've...
"""

import re
import logging
from typing import List

from ..models import LyricLine, LyricSyllable


logger = logging.getLogger(__name__)


# Regex for YRC line: [startTime,duration]content
LINE_PATTERN = re.compile(r'\[(\d+),(\d+)\](.*)')

# Regex for YRC syllable: (start,dur,0)text
SYLLABLE_PATTERN = re.compile(r'\((\d+),(\d+),\d+\)([^(\[]*)')


def parse(yrc_text: str) -> List[LyricLine]:
    """
    Parse YRC format lyrics (Netease word-by-word).
    
    Args:
        yrc_text: YRC format lyrics string
    
    Returns:
        List of LyricLine objects with syllables
    """
    if not yrc_text:
        return []
    
    result = []
    lines = yrc_text.split('\n')
    
    for line_str in lines:
        line_str = line_str.strip()
        if not line_str:
            continue
        
        # Match line pattern
        line_match = LINE_PATTERN.match(line_str)
        if not line_match:
            continue
        
        start_time = int(line_match.group(1))
        duration = int(line_match.group(2))
        syllables_str = line_match.group(3)
        
        # Parse syllables
        syllables = []
        plain_text = ""
        
        for syllable_match in SYLLABLE_PATTERN.finditer(syllables_str):
            syllable_start = int(syllable_match.group(1))
            syllable_duration = int(syllable_match.group(2))
            syllable_text = syllable_match.group(3)
            
            syllables.append(LyricSyllable(
                start_time=syllable_start,
                duration=syllable_duration,
                text=syllable_text
            ))
            plain_text += syllable_text
        
        # Only add lines with syllables
        if syllables:
            result.append(LyricLine(
                start_time=start_time,
                duration=duration,
                plain_text=plain_text,
                syllables=syllables
            ))
    
    logger.debug(f"YRC parser: parsed {len(result)} lines")
    
    return result
