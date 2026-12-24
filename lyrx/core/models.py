"""
LyrX Core Data Models.
Pure Pydantic v2 schemas shared across core, providers, engine, and server layers.
Field names preserve 100% compatibility with the existing REST API contract.
"""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

LyricMode = Literal["word", "line"]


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
    """Complete lyrics data structure with main, translation, and romaji tracks."""

    main: List[LyricLine] = Field(default_factory=list, description="Main lyrics")
    translation: List[LyricLine] = Field(default_factory=list, description="Translated lyrics")
    romaji: List[LyricLine] = Field(default_factory=list, description="Romanized/phonetic lyrics")


class TrackMetadata(BaseModel):
    """Track metadata from player for searching."""

    title: str
    artist: str = ""
    album: str = ""
    duration: int = 0  # milliseconds


class SearchResult(BaseModel):
    """Unified search result from any provider."""

    title: str
    artists: List[str] = Field(default_factory=list)
    artist_string: str = ""
    album: str = ""
    album_artists: List[str] = Field(default_factory=list)
    duration: int = 0  # milliseconds

    source: str = ""
    source_id: str = ""

    has_word_by_word: bool = False
    has_translation: bool = False
    has_romaji: bool = False

    match_score: float = 0.0
    custom_data: Dict[str, Any] = Field(default_factory=dict)


class MatchInfo(BaseModel):
    """Matched track summary returned alongside lyrics."""

    title: str
    artists: List[str]
    album: str
    duration: int
    source: str
    source_id: str
    match_score: float

    @classmethod
    def from_search_result(cls, result: SearchResult) -> "MatchInfo":
        return cls(
            title=result.title,
            artists=result.artists,
            album=result.album,
            duration=result.duration,
            source=result.source,
            source_id=result.source_id,
            match_score=result.match_score,
        )


class LyricResult(BaseModel):
    """Domain-level result returned by LyrxClient."""

    ok: bool
    message: str
    match: Optional[MatchInfo] = None
    lyrics: Optional[LyricsData] = None
    instrumental: bool = False
    latency_ms: float = 0.0
    provider_latencies_ms: Dict[str, float] = Field(default_factory=dict)
