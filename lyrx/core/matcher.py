"""
Track Metadata Matcher.

Pure multi-dimensional scoring engine for candidate search results:
- Traditional -> Simplified Chinese normalization (zhconv)
- Bracket/decoration stripping & Kugou "Artist - Title" prefix stripping
- Cover/remix guard to reject covers when original track is requested
- Weighted title (1.0), artist (1.0), duration (1.0), album (0.4) scoring
"""

import re
from typing import List, Optional

from .models import SearchResult, TrackMetadata

try:
    import zhconv

    HAS_ZHCONV = True
except ImportError:
    HAS_ZHCONV = False

WEIGHT_NAME = 1.0
WEIGHT_ARTIST = 1.0
WEIGHT_DURATION = 1.0
WEIGHT_ALBUM = 0.4

SCORE_PERFECT = 7
SCORE_VERY_HIGH = 6
SCORE_HIGH = 5
SCORE_MEDIUM = 4
SCORE_LOW = 2
SCORE_NO_MATCH = 0
MAX_SINGLE_SCORE = 7

_BRACKETS_RE = re.compile(r"[\(\[【（].*?[\)\]】）]")
_FEAT_RE = re.compile(r"\b(?:feat\.?|ft\.?)\s+.*$", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_COVER_MARKERS = ("原唱", "翻唱", "cover")
_ARTIST_SPLIT_RE = re.compile(r"[,、/&]+")


def to_simplified(text: str) -> str:
    """Convert traditional Chinese characters to simplified Chinese."""
    if not text:
        return ""
    if HAS_ZHCONV:
        return zhconv.convert(text, "zh-cn")
    return text


def get_core_name(name: str) -> str:
    """Extract normalized core name by stripping brackets and common decorations."""
    if not name:
        return ""
    result = to_simplified(name).lower()
    result = _BRACKETS_RE.sub("", result)
    result = _FEAT_RE.sub("", result)
    result = result.replace("acoustic version", "")
    result = result.replace("live", "")
    result = _WHITESPACE_RE.sub(" ", result)
    return result.strip(" -–—_")


def strip_artist_prefix(title: str, artists: List[str]) -> str:
    """
    Strip leading 'Artist - Title' or 'Artist-Title' prefix commonly returned
    by Kugou for English/remix tracks when the prefix matches a known artist.
    """
    if not title or not artists:
        return title

    norm_title = to_simplified(title).strip()
    lower_title = norm_title.lower()

    for artist in artists:
        norm_artist = to_simplified(artist).strip().lower()
        if not norm_artist:
            continue
        if lower_title.startswith(norm_artist):
            rest = norm_title[len(norm_artist) :].lstrip()
            if rest and rest[0] in ("-", "–", "—", ":"):
                stripped = rest[1:].strip()
                if stripped:
                    return stripped
    return title


def _has_cover_marker(text: str) -> bool:
    lower = to_simplified(text).lower()
    return any(marker in lower for marker in _COVER_MARKERS)


def calculate_name_score(
    track_name: str,
    result_name: str,
    track_artists: Optional[List[str]] = None,
    result_artists: Optional[List[str]] = None,
) -> int:
    """Calculate title/album match score (0..7)."""
    if not track_name or not result_name:
        return SCORE_NO_MATCH

    # Reject obvious cover versions when the user did not ask for a cover
    if _has_cover_marker(result_name) and not _has_cover_marker(track_name):
        return SCORE_NO_MATCH

    name1_raw = to_simplified(track_name).lower().strip()
    name2_raw = to_simplified(result_name).lower().strip()

    if name1_raw == name2_raw:
        return SCORE_PERFECT

    # Strip artist prefix if present (e.g. Kugou "Ed Sheeran-Shape Of You (...)")
    known_artists = list(track_artists or []) + list(result_artists or [])
    result_unprefixed = strip_artist_prefix(result_name, known_artists)

    name1_clean = get_core_name(track_name)
    name2_clean = get_core_name(result_unprefixed)
    if not name1_clean or not name2_clean:
        return SCORE_NO_MATCH

    if name1_clean == name2_clean:
        return SCORE_VERY_HIGH

    if name2_clean in name1_raw or (len(name1_clean) >= 2 and name1_clean in name2_clean):
        return SCORE_HIGH

    return SCORE_NO_MATCH


def calculate_artist_score(
    track_artists: List[str],
    track_title: str,
    result_artists: List[str],
) -> int:
    """Calculate artist match score (0..7)."""
    if not result_artists:
        return SCORE_NO_MATCH

    list1 = [to_simplified(a).strip().lower() for a in track_artists if a and a.strip()]
    list2 = [to_simplified(a).strip().lower() for a in result_artists if a and a.strip()]

    if list1 and list2:
        match_count = sum(1 for artist in list2 if artist in list1)

        if match_count == len(list1) == len(list2):
            return SCORE_PERFECT

        if len(list1) > 5 and ("various" in list2[0] or "群星" in list2[0]):
            return SCORE_VERY_HIGH

        if len(list1) == 1 and len(list2) > 1 and list1[0].startswith(list2[0]):
            return SCORE_HIGH

        if match_count == 1 and len(list1) == 1:
            return SCORE_MEDIUM

        if match_count >= 1:
            return SCORE_LOW
    elif not list1 and list2:
        normalized_title = to_simplified(track_title).lower()
        for result_artist in list2:
            if result_artist in normalized_title:
                return SCORE_HIGH

    return SCORE_NO_MATCH


def calculate_duration_score(track_duration: int, result_duration: int) -> int:
    """Calculate duration match score (0..7), or -1 if inapplicable."""
    if track_duration <= 0 or result_duration <= 0:
        return -1

    diff = abs(track_duration - result_duration)
    if diff < 1500:
        return SCORE_PERFECT
    if diff < 3000:
        return SCORE_VERY_HIGH
    if diff < 5000:
        return SCORE_HIGH
    if diff < 10000:
        return SCORE_MEDIUM
    if diff < 20000:
        return SCORE_LOW
    return SCORE_NO_MATCH


def calculate_score(track: TrackMetadata, result: SearchResult) -> float:
    """Calculate overall weighted match score (0.0..1.0) and store on result.match_score."""
    track_artists = [a.strip() for a in _ARTIST_SPLIT_RE.split(track.artist) if a.strip()] if track.artist else []

    name_score = calculate_name_score(
        track.title,
        result.title,
        track_artists=track_artists,
        result_artists=result.artists,
    )
    artist_score = calculate_artist_score(track_artists, track.title, result.artists)
    album_score = calculate_name_score(track.album, result.album) if (track.album and result.album) else 0
    duration_score = calculate_duration_score(track.duration, result.duration)

    total_score = name_score * WEIGHT_NAME + artist_score * WEIGHT_ARTIST
    max_possible = MAX_SINGLE_SCORE * (WEIGHT_NAME + WEIGHT_ARTIST)

    if track.album and result.album:
        total_score += album_score * WEIGHT_ALBUM
        max_possible += MAX_SINGLE_SCORE * WEIGHT_ALBUM

    if duration_score != -1:
        total_score += duration_score * WEIGHT_DURATION
        max_possible += MAX_SINGLE_SCORE * WEIGHT_DURATION

    result.match_score = total_score / max_possible if max_possible > 0 else 0.0
    return result.match_score
