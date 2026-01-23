"""
Base Provider
Abstract base class for all lyric providers.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Tuple
import httpx
import logging

from ..models import SearchResult, LyricsData, TrackMetadata


logger = logging.getLogger(__name__)


class BaseProvider(ABC):
    """Abstract base class for lyric providers."""
    
    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    @abstractmethod
    def source_name(self) -> str:
        """Return the provider source name."""
        pass
    
    async def get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client
    
    async def close(self):
        """Close HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None
    
    @abstractmethod
    async def search(self, metadata: TrackMetadata) -> List[SearchResult]:
        """
        Search for songs matching the given metadata.
        
        Args:
            metadata: Track metadata to search for
        
        Returns:
            List of search results
        """
        pass
    
    @abstractmethod
    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        """
        Search for songs by keyword.
        
        Args:
            keyword: Search keyword
        
        Returns:
            List of search results
        """
        pass
    
    @abstractmethod
    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        """
        Fetch lyrics for a search result.
        
        Args:
            result: Search result to fetch lyrics for
        
        Returns:
            Tuple of (LyricsData or None, is_instrumental)
        """
        pass
