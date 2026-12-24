"""
HTTP Request / Response Schemas (100% backward-compatible with v1 REST contract).
"""

from typing import List, Optional

from pydantic import BaseModel, Field

from lyrx.core.models import LyricsData, MatchInfo, SearchResult
from lyrx.providers import DEFAULT_PROVIDER_ORDER


class LyricsRequest(BaseModel):
    """Request body for POST /api/v1/lyrics."""

    title: str = Field(default="", description="Song title (required unless source+source_id given)")
    artist: str = Field(default="", description="Artist name")
    album: str = Field(default="", description="Album name")
    duration_ms: int = Field(default=0, description="Song duration in milliseconds")
    position_ms: int = Field(default=0, description="Current playback position in milliseconds")
    force_refresh: bool = Field(default=False, description="Force refresh, bypass cache")
    prefer_sources: List[str] = Field(
        default_factory=lambda: list(DEFAULT_PROVIDER_ORDER),
        description="Preferred source priority order",
    )
    # Optional direct candidate fetch
    source: Optional[str] = Field(default=None, description="Explicit provider name for direct ID fetch")
    source_id: Optional[str] = Field(default=None, description="Canonical provider song ID / hash")


class LyricsResponse(BaseModel):
    """Response body for POST /api/v1/lyrics."""

    ok: bool
    message: str
    match: Optional[MatchInfo] = None
    lyrics: Optional[LyricsData] = None
    instrumental: bool = False


class SearchRequest(BaseModel):
    """Request body for POST /api/v1/search."""

    keyword: str = Field(description="Search keyword")
    sources: List[str] = Field(
        default_factory=lambda: list(DEFAULT_PROVIDER_ORDER),
        description="Sources to search concurrently",
    )


class SearchResponse(BaseModel):
    """Response body for POST /api/v1/search."""

    ok: bool
    results: List[SearchResult] = Field(default_factory=list)
