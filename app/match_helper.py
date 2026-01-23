"""
Match Helper
Ported from the original C++ match_helper.cpp implementation.

Provides match scoring for search results against track metadata.
"""

import re
import logging
from typing import List

try:
    import zhconv
    HAS_ZHCONV = True
except ImportError:
    HAS_ZHCONV = False

from .models import TrackMetadata, SearchResult


logger = logging.getLogger(__name__)


# Weight constants
WEIGHT_NAME = 1.0
WEIGHT_ARTIST = 1.0
WEIGHT_DURATION = 1.0
WEIGHT_ALBUM = 0.4

# Score constants
SCORE_PERFECT = 7
SCORE_VERY_HIGH = 6
SCORE_HIGH = 5
SCORE_MEDIUM = 4
SCORE_LOW = 2
SCORE_NO_MATCH = 0
MAX_SINGLE_SCORE = 7


def to_simplified(text: str) -> str:
    """Convert traditional Chinese to simplified Chinese."""
    if HAS_ZHCONV:
        return zhconv.convert(text, 'zh-cn')
    return text


def get_core_name(name: str) -> str:
    """
    Extract the core part of a name by removing brackets and common decorations.
    """
    if not name:
        return ""
    
    result = name
    
    # Convert to simplified and lowercase
    result = to_simplified(result).lower()
    
    # Remove all types of brackets and their contents
    result = re.sub(r'[\(\[【（].*?[\)\]】）]', '', result)
    
    # Remove common decoration words
    result = result.replace('acoustic version', '')
    result = result.replace('live', '')
    
    return result.strip()


def calculate_name_score(track_name: str, result_name: str) -> int:
    """
    Calculate name matching score.
    Uses asymmetric processing - track name stays "dirty", result name is cleaned.
    """
    if not track_name or not result_name:
        return SCORE_NO_MATCH
    
    # Raw track name (only lowercase)
    name1_raw = track_name.lower()
    
    # Clean result name
    name2_clean = get_core_name(result_name)
    
    if not name2_clean:
        return SCORE_NO_MATCH
    
    # Rule A: Perfect match if raw names are equal
    if name1_raw == result_name.lower():
        return SCORE_PERFECT
    
    # Rule B: Core match if cleaned names are equal
    name1_clean = get_core_name(track_name)
    if name1_clean == name2_clean:
        return SCORE_VERY_HIGH
    
    # Rule C: Containment match
    if name2_clean in name1_raw:
        return SCORE_HIGH
    
    return SCORE_NO_MATCH


def calculate_artist_score(track_artists: List[str], track_title: str, result_artists: List[str]) -> int:
    """
    Calculate artist matching score.
    """
    if not result_artists:
        return SCORE_NO_MATCH
    
    # Check if track_artists is effectively empty
    track_artists_empty = not track_artists or (len(track_artists) == 1 and not track_artists[0])
    
    if not track_artists_empty:
        # Mode A: Compare artist lists
        list1 = [to_simplified(a).lower() for a in track_artists if a]
        list2 = [to_simplified(a).lower() for a in result_artists if a]
        
        if not list1 or not list2:
            return SCORE_NO_MATCH
        
        match_count = sum(1 for artist in list2 if artist in list1)
        
        if match_count == len(list1) == len(list2):
            return SCORE_PERFECT
        
        # Handle "various artists" case
        if len(list1) > 5 and ('various' in list2[0] or '群星' in list2[0]):
            return SCORE_VERY_HIGH
        
        # Partial match
        if len(list1) == 1 and len(list2) > 1 and list1[0].startswith(list2[0]):
            return SCORE_HIGH
        
        if match_count == 1 and len(list1) == 1:
            return SCORE_MEDIUM
        
        if match_count >= 1:
            return SCORE_LOW
    else:
        # Mode B: Check if artist name is in track title
        normalized_title = track_title.lower()
        for result_artist in result_artists:
            if result_artist.lower() in normalized_title:
                return SCORE_HIGH
    
    return SCORE_NO_MATCH


def calculate_duration_score(track_duration: int, result_duration: int) -> int:
    """
    Calculate duration matching score.
    Returns -1 if duration comparison is not applicable.
    """
    if track_duration == 0 or result_duration == 0:
        return -1  # Cannot compare
    
    diff = abs(track_duration - result_duration)
    
    if diff < 1500:  # Within 1.5 seconds
        return SCORE_PERFECT
    if diff < 3000:  # Within 3 seconds
        return SCORE_VERY_HIGH
    if diff < 5000:  # Within 5 seconds
        return SCORE_HIGH
    if diff < 10000:  # Within 10 seconds
        return SCORE_MEDIUM
    if diff < 20000:  # Within 20 seconds
        return SCORE_LOW
    
    return SCORE_NO_MATCH


def calculate_score(track: TrackMetadata, result: SearchResult) -> float:
    """
    Calculate overall match score for a search result against track metadata.
    
    Args:
        track: Track metadata from player
        result: Search result to score
    
    Returns:
        Match score (0.0 - 1.0), also stored in result.match_score
    """
    # Parse track artists
    track_artists = []
    if track.artist:
        track_artists = [a.strip() for a in track.artist.split(',') if a.strip()]
    
    # Calculate individual scores
    name_score = calculate_name_score(track.title, result.title)
    artist_score = calculate_artist_score(track_artists, track.title, result.artists)
    album_score = calculate_name_score(track.album, result.album)
    duration_score = calculate_duration_score(track.duration, result.duration)
    
    # Calculate weighted total
    total_score = 0.0
    max_possible = 0.0
    
    # Name score
    total_score += name_score * WEIGHT_NAME
    max_possible += MAX_SINGLE_SCORE * WEIGHT_NAME
    
    # Artist score
    total_score += artist_score * WEIGHT_ARTIST
    max_possible += MAX_SINGLE_SCORE * WEIGHT_ARTIST
    
    # Album score (only if both have album info)
    if track.album and result.album:
        total_score += album_score * WEIGHT_ALBUM
        max_possible += MAX_SINGLE_SCORE * WEIGHT_ALBUM
    
    # Duration score (only if valid)
    if duration_score != -1:
        total_score += duration_score * WEIGHT_DURATION
        max_possible += MAX_SINGLE_SCORE * WEIGHT_DURATION
    
    # Calculate final score
    if max_possible > 0:
        result.match_score = total_score / max_possible
    else:
        result.match_score = 0.0
    
    logger.debug(
        f"Match score for '{result.title}': "
        f"name={name_score}, artist={artist_score}, album={album_score}, "
        f"duration={duration_score}, final={result.match_score:.4f}"
    )
    
    return result.match_score
