"""
LyrX Server - Data Models
Pydantic models for request/response validation and internal data structures.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# =============================================================================
# Lyric Data Models
# =============================================================================

class LyricSyllable(BaseModel):
    """Single word/syllable timing and text."""
    start_time: int = Field(description="Absolute start time in milliseconds")
    duration: int = Field(description="Duration in milliseconds")
    text: str = Field(description="Syllable text")
    phonetic_text: Optional[str] = Field(default=None, description="Phonetic/romaji text")


class LyricLine(BaseModel):
    """A single lyric line with timing and optional word-by-word syllables."""
    start_time: int = Field(description="Line start time in milliseconds")
    duration: int = Field(default=0, description="Line duration in milliseconds")
    plain_text: str = Field(description="Full line text")
    phonetic_text: Optional[str] = Field(default=None, description="Full line phonetic text")
    syllables: List[LyricSyllable] = Field(default_factory=list, description="Word-by-word syllables")


class LyricsData(BaseModel):
    """Complete lyrics data structure with main lyrics and optional translations."""
    main: List[LyricLine] = Field(default_factory=list, description="Main lyrics")
    translation: List[LyricLine] = Field(default_factory=list, description="Translated lyrics")
    romaji: List[LyricLine] = Field(default_factory=list, description="Romanized/phonetic lyrics")


# =============================================================================
# Search & Match Models
# =============================================================================

class TrackMetadata(BaseModel):
    """Track metadata from player for searching."""
    title: str
    artist: str = ""
    album: str = ""
    duration: int = 0  # Duration in milliseconds


class SearchResult(BaseModel):
    """Unified search result from any provider."""
    # Core metadata
    title: str
    artists: List[str] = Field(default_factory=list)
    artist_string: str = ""
    album: str = ""
    album_artists: List[str] = Field(default_factory=list)
    duration: int = 0  # milliseconds
    
    # Source info
    source: str = ""  # e.g., "QQMusic", "Netease", "Kugou", "Lrclib"
    source_id: str = ""  # Platform-specific song ID
    
    # Available lyric types flags
    has_word_by_word: bool = False
    has_translation: bool = False
    has_romaji: bool = False
    
    # Matching
    match_score: float = 0.0  # 0.0 - 1.0
    
    # Provider-specific data
    custom_data: Dict[str, Any] = Field(default_factory=dict)


# =============================================================================
# API Request/Response Models
# =============================================================================

class LyricsRequest(BaseModel):
    """Request body for /api/v1/lyrics endpoint."""
    title: str = Field(description="Song title")
    artist: str = Field(default="", description="Artist name")
    album: str = Field(default="", description="Album name")
    duration_ms: int = Field(default=0, description="Song duration in milliseconds")
    position_ms: int = Field(default=0, description="Current playback position in milliseconds")
    force_refresh: bool = Field(default=False, description="Force refresh, bypass cache")
    prefer_sources: List[str] = Field(
        default_factory=lambda: ["QQMusic", "Netease", "Kugou", "Lrclib"],
        description="Preferred source priority order"
    )


class MatchInfo(BaseModel):
    """Match information in the response."""
    title: str
    artists: List[str]
    album: str
    duration: int
    source: str
    source_id: str
    match_score: float


class LyricsResponse(BaseModel):
    """Response body for /api/v1/lyrics endpoint."""
    ok: bool
    message: str  # "matched", "no_match", "no_lyrics", "instrumental", etc.
    match: Optional[MatchInfo] = None
    lyrics: Optional[LyricsData] = None
    instrumental: bool = False


class SearchRequest(BaseModel):
    """Request body for /api/v1/search endpoint."""
    keyword: str = Field(description="Search keyword")
    sources: List[str] = Field(
        default_factory=lambda: ["QQMusic", "Netease", "Kugou", "Lrclib"],
        description="Sources to search"
    )


class SearchResponse(BaseModel):
    """Response body for /api/v1/search endpoint."""
    ok: bool
    results: List[SearchResult] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Error response model."""
    ok: bool = False
    message: str
    detail: Optional[str] = None
