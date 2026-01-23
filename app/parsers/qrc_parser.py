"""
QRC Parser
Ported from the original C++ qrc_parser.cpp implementation.

Parses QQ Music QRC format (word-by-word lyrics):
[startTime,duration]text(start,dur)text(start,dur)...

Also supports standard LRC-like format within QRC.
"""

import re
import logging
from typing import List, Optional

from ..models import LyricLine, LyricSyllable, LyricsData


logger = logging.getLogger(__name__)


# Regex for QRC line time: [startTime,duration]
LINE_TIME_PATTERN = re.compile(r'\[(\d+),(\d+)\]')

# Regex for QRC syllable: text(start,dur)
SYLLABLE_PATTERN = re.compile(r'(.*?)\((\d+),(\d+)\)')

# Regex for standard LRC format: [mm:ss.xx]text
LRC_PATTERN = re.compile(r'\[(\d{2}):(\d{2})\.(\d{2,3})\](.*)')


def parse_syllable_line(line: str) -> Optional[LyricLine]:
    """Parse a line with syllable timing."""
    # Remove line time pattern first
    line_without_time = LINE_TIME_PATTERN.sub('', line).strip()
    
    if not line_without_time:
        return None
    
    syllables = []
    for match in SYLLABLE_PATTERN.finditer(line_without_time):
        text = match.group(1)
        start_ms = int(match.group(2))
        dur_ms = int(match.group(3))
        
        syllables.append({
            'text': text,
            'start_time': start_ms,
            'end_time': start_ms + dur_ms
        })
    
    if not syllables:
        return None
    
    start_time = syllables[0]['start_time']
    plain_text = ""
    lyric_syllables = []
    
    for syl in syllables:
        lyric_syllables.append(LyricSyllable(
            start_time=syl['start_time'],
            duration=syl['end_time'] - syl['start_time'],
            text=syl['text']
        ))
        plain_text += syl['text']
    
    return LyricLine(
        start_time=start_time,
        duration=0,
        plain_text=plain_text,
        syllables=lyric_syllables
    )


def parse_normal_line(line: str) -> Optional[LyricLine]:
    """Parse a standard LRC-like line."""
    match = LRC_PATTERN.match(line)
    if not match:
        return None
    
    minutes = int(match.group(1))
    seconds = int(match.group(2))
    ms_str = match.group(3)
    text = match.group(4).strip()
    
    if len(ms_str) == 2:
        milliseconds = int(ms_str) * 10
    else:
        milliseconds = int(ms_str)
    
    time_ms = (minutes * 60 + seconds) * 1000 + milliseconds
    
    if not text:
        return None
    
    return LyricLine(
        start_time=time_ms,
        duration=0,
        plain_text=text
    )


def parse_single_lrc(lrc_text: str) -> List[LyricLine]:
    """Parse a single LRC/QRC text into lyric lines."""
    if not lrc_text:
        return []
    
    result = []
    lines = re.split(r'\r\n|\n|\r', lrc_text.strip())
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # Try syllable line first
        syllable_line = parse_syllable_line(line)
        if syllable_line and syllable_line.syllables:
            result.append(syllable_line)
            continue
        
        # Try normal LRC line
        normal_line = parse_normal_line(line)
        if normal_line:
            result.append(normal_line)
    
    # Calculate durations
    for i in range(len(result) - 1):
        result[i].duration = result[i + 1].start_time - result[i].start_time
    
    if result:
        result[-1].duration = 5000
    
    return result


def parse(main_lrc: str, translation_lrc: str = "", romaji_lrc: str = "") -> LyricsData:
    """
    Parse QRC format lyrics with optional translation and romaji.
    
    Args:
        main_lrc: Main lyrics in QRC/LRC format
        translation_lrc: Translation lyrics in QRC/LRC format
        romaji_lrc: Romaji/phonetic lyrics in QRC/LRC format
    
    Returns:
        LyricsData object with main lyrics, translations, and romaji
    """
    result = LyricsData()
    
    result.main = parse_single_lrc(main_lrc)
    result.translation = parse_single_lrc(translation_lrc)
    romaji_lines = parse_single_lrc(romaji_lrc)
    
    # Handle line count mismatch for [kana:...] prefix
    if (result.main and result.translation and 
        len(result.main) > len(result.translation)):
        if result.main[0].plain_text and '[kana:' in result.main[0].plain_text:
            logger.debug("Removing erroneous first line with [kana:] prefix")
            result.main = result.main[1:]
    
    # Merge syllable-based phonetics with main lyrics
    if romaji_lines and result.main and romaji_lines[0].syllables:
        logger.debug("Merging syllable-based phonetics with main lyrics")
        
        all_romaji_syllables = []
        for line in romaji_lines:
            all_romaji_syllables.extend(line.syllables)
        
        if all_romaji_syllables:
            romaji_cursor = 0
            for main_line in result.main:
                for main_syllable in main_line.syllables:
                    start_time = main_syllable.start_time
                    end_time = main_syllable.start_time + main_syllable.duration
                    merged_phonetic = ""
                    
                    for i in range(romaji_cursor, len(all_romaji_syllables)):
                        romaji_syl = all_romaji_syllables[i]
                        if romaji_syl.start_time >= start_time and romaji_syl.start_time < end_time:
                            merged_phonetic += romaji_syl.text
                        if romaji_syl.start_time >= end_time:
                            if i > 0:
                                romaji_cursor = i - 1
                            break
                    
                    main_syllable.phonetic_text = merged_phonetic
    
    # Generate romaji lines from syllable phonetics
    result.romaji = []
    for main_line in result.main:
        phonetic_text = main_line.phonetic_text or ""
        if not phonetic_text:
            phonetic_text = "".join(s.phonetic_text or "" for s in main_line.syllables)
        
        if phonetic_text:
            result.romaji.append(LyricLine(
                start_time=main_line.start_time,
                duration=main_line.duration,
                plain_text=phonetic_text
            ))
    
    logger.debug(f"QRC parser: main={len(result.main)}, trans={len(result.translation)}, romaji={len(result.romaji)}")
    
    return result
