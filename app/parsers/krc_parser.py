"""
KRC Parser
Ported from the original C++ krc_parser.cpp implementation.

Parses Kugou KRC format (word-by-word lyrics):
[startTime,duration]<offset,dur,0>text<offset,dur,0>text...

Also parses the [language:...] tag for translations and phonetics.
"""

import re
import base64
import json
import logging
from typing import List, Optional

from ..models import LyricLine, LyricSyllable, LyricsData


logger = logging.getLogger(__name__)


# Regex for KRC line timestamp: [startTime,duration]
TIME_PATTERN = re.compile(r'\[(\d+),(\d+)\]')

# Regex for KRC word: <offset,duration,0>text
WORD_PATTERN = re.compile(r'<(\d+),(\d+),\d+>([^<]*)')

# Regex for language tag: [language:base64data]
LANGUAGE_PATTERN = re.compile(r'\[language:(.*?)\]')


def parse_line(line_text: str) -> Optional[LyricLine]:
    """
    Parse a single KRC lyric line.
    
    Args:
        line_text: Single line of KRC lyrics
    
    Returns:
        LyricLine object or None if parsing fails
    """
    # Match time pattern
    time_match = TIME_PATTERN.match(line_text)
    if not time_match:
        return None
    
    start_time = int(time_match.group(1))
    
    # Parse words
    syllables = []
    plain_text = ""
    
    for word_match in WORD_PATTERN.finditer(line_text):
        offset = int(word_match.group(1))
        duration = int(word_match.group(2))
        text = word_match.group(3)
        
        if text:
            syllables.append(LyricSyllable(
                start_time=start_time + offset,
                duration=duration,
                text=text
            ))
            plain_text += text
    
    if not syllables:
        return None
    
    return LyricLine(
        start_time=start_time,
        duration=0,  # Will be calculated later
        plain_text=plain_text,
        syllables=syllables
    )


def parse(krc_text: str) -> LyricsData:
    """
    Parse KRC format lyrics.
    
    Args:
        krc_text: KRC format lyrics string
    
    Returns:
        LyricsData object with main lyrics, translations, and romaji
    """
    result = LyricsData()
    
    if not krc_text:
        return result
    
    lines = krc_text.split('\n')
    
    # Step 1: Parse main lyrics
    for line in lines:
        line = line.strip()
        if line.startswith('[') and len(line) > 4 and line[1].isdigit():
            parsed_line = parse_line(line)
            if parsed_line and parsed_line.syllables:
                result.main.append(parsed_line)
    
    if not result.main:
        return result
    
    # Step 2: Parse [language:...] tag for translations and phonetics
    lang_match = LANGUAGE_PATTERN.search(krc_text)
    if lang_match:
        try:
            base64_content = lang_match.group(1)
            json_data = base64.b64decode(base64_content)
            lang_obj = json.loads(json_data)
            
            content_array = lang_obj.get('content', [])
            
            for content_item in content_array:
                lyric_type = content_item.get('type', -1)
                lyric_content = content_item.get('lyricContent', [])
                
                if lyric_type == 1:
                    # Translation (type 1)
                    for line_arr in lyric_content:
                        if line_arr:
                            text = line_arr[0] if isinstance(line_arr, list) else str(line_arr)
                            if text:
                                result.translation.append(LyricLine(
                                    start_time=0,
                                    duration=0,
                                    plain_text=text
                                ))
                
                elif lyric_type == 0:
                    # Word-by-word phonetics (type 0)
                    for line_idx, syllables_arr in enumerate(lyric_content):
                        if line_idx >= len(result.main):
                            break
                        
                        full_phonetic = ""
                        for syl_idx, phonetic in enumerate(syllables_arr):
                            if syl_idx < len(result.main[line_idx].syllables):
                                result.main[line_idx].syllables[syl_idx].phonetic_text = phonetic
                            full_phonetic += phonetic
                        
                        result.main[line_idx].phonetic_text = full_phonetic
        
        except Exception as e:
            logger.warning(f"Failed to parse KRC language tag: {e}")
    
    # Step 3: Calculate line durations
    for i in range(len(result.main) - 1):
        result.main[i].duration = result.main[i + 1].start_time - result.main[i].start_time
    
    # Set last line duration
    if result.main:
        last_line = result.main[-1]
        if last_line.syllables:
            last_syllable = last_line.syllables[-1]
            estimated_duration = (last_syllable.start_time + last_syllable.duration) - last_line.start_time
            last_line.duration = max(3000, estimated_duration)
        else:
            last_line.duration = 5000
    
    # Step 4: Generate romaji lines from phonetic text
    for main_line in result.main:
        if main_line.phonetic_text:
            result.romaji.append(LyricLine(
                start_time=main_line.start_time,
                duration=main_line.duration,
                plain_text=main_line.phonetic_text
            ))
    
    logger.debug(f"KRC parser: main={len(result.main)}, trans={len(result.translation)}, romaji={len(result.romaji)}")
    
    return result
