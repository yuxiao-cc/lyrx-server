"""
LRC Parser
Ported from the original C++ lrc_parser.cpp implementation.

Parses standard LRC format:
[mm:ss.xx]text
[mm:ss.xxx]text

Supports multiple timestamps per line.
"""

import re
import logging
from typing import List

from ..models import LyricLine


logger = logging.getLogger(__name__)


# Regex for LRC timestamp: [mm:ss.xx] or [mm:ss.xxx]
LRC_PATTERN = re.compile(r'\[(\d{2}):(\d{2})\.?(\d{2,3})\](.*)')


def parse(lrc_text: str) -> List[LyricLine]:
    """
    Parse LRC format lyrics.
    
    Args:
        lrc_text: LRC format lyrics string
    
    Returns:
        List of LyricLine objects sorted by start time
    """
    if not lrc_text:
        return []
    
    time_map = {}  # timestamp -> text
    
    lines = lrc_text.split('\n')
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # Find all timestamp matches in the line
        matches = list(LRC_PATTERN.finditer(line))
        if not matches:
            continue
        
        lyric_text = ""
        timestamps = []
        
        for match in matches:
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            milliseconds_str = match.group(3)
            
            # Handle both 2 and 3 digit milliseconds
            if len(milliseconds_str) == 2:
                milliseconds = int(milliseconds_str) * 10
            else:
                milliseconds = int(milliseconds_str)
            
            timestamp = (minutes * 60 + seconds) * 1000 + milliseconds
            timestamps.append(timestamp)
            lyric_text = match.group(4).strip()
        
        # Add each timestamp with the same text
        for ts in timestamps:
            if lyric_text:  # Only add non-empty lyrics
                time_map[ts] = lyric_text
    
    # Convert to LyricLine list and sort by time
    result = []
    for ts in sorted(time_map.keys()):
        result.append(LyricLine(
            start_time=ts,
            duration=0,
            plain_text=time_map[ts]
        ))
    
    # Calculate durations
    for i in range(len(result) - 1):
        result[i].duration = result[i + 1].start_time - result[i].start_time
    
    # Set default duration for last line
    if result:
        result[-1].duration = 5000
    
    logger.debug(f"LRC parser: parsed {len(result)} lines")
    
    return result
