"""
L1 Provider Base Class.
All providers receive an injected httpx.AsyncClient (no hidden global clients)
and must raise ProviderUpstreamError on upstream/network failures.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

import httpx

from ..core.models import LyricsData, SearchResult, TrackMetadata


class BaseProvider(ABC):
    """Abstract base class for lyric providers."""

    def __init__(self, client: httpx.AsyncClient, user_agent: str = "LyrX/2.0"):
        self._client = client
        self._user_agent = user_agent

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Canonical provider identifier (e.g., 'QQMusic')."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable provider description."""

    async def search(self, metadata: TrackMetadata) -> List[SearchResult]:
        """Search songs matching track metadata."""
        keyword = f"{metadata.title} {metadata.artist}".strip()
        return await self.search_keyword(keyword)

    @abstractmethod
    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        """Search songs by raw keyword."""

    @abstractmethod
    async def fetch_lyrics_by_id(
        self,
        source_id: str,
        *,
        title: str = "",
        duration_ms: int = 0,
    ) -> Tuple[Optional[LyricsData], bool]:
        """Fetch lyrics directly by canonical provider source_id."""

    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        """Fetch lyrics for a SearchResult."""
        return await self.fetch_lyrics_by_id(
            result.source_id,
            title=result.title,
            duration_ms=result.duration,
        )
