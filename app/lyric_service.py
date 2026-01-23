"""
Lyric Service
Orchestrates the complete lyrics fetching workflow.
"""

import logging
from typing import Optional, Tuple

from .models import TrackMetadata, SearchResult, LyricsData, MatchInfo
from .search_service import get_search_service
from .cache import get_cache


logger = logging.getLogger(__name__)


class LyricService:
    """
    Main service for fetching lyrics.
    
    Workflow:
    1. Check cache
    2. Search for matching song
    3. Fetch lyrics from provider
    4. Cache result
    5. Return lyrics
    """
    
    async def get_lyrics(
        self,
        title: str,
        artist: str = "",
        album: str = "",
        duration_ms: int = 0,
        force_refresh: bool = False,
        prefer_sources: Optional[list] = None
    ) -> Tuple[Optional[MatchInfo], Optional[LyricsData], bool, str]:
        """
        Get lyrics for a track.
        
        Args:
            title: Song title
            artist: Artist name
            album: Album name
            duration_ms: Duration in milliseconds
            force_refresh: Force bypass cache
            prefer_sources: Preferred source priority
        
        Returns:
            Tuple of (match_info, lyrics_data, is_instrumental, message)
        """
        if not title:
            return None, None, False, "invalid_request"
        
        # Default source priority
        if prefer_sources is None:
            prefer_sources = ["QQMusic", "Netease", "Kugou", "Lrclib"]
        
        cache = get_cache()
        search_service = get_search_service()
        
        # Check cache
        if not force_refresh:
            cached = cache.get(title, artist, duration_ms)
            if cached:
                match, lyrics_data, is_instrumental = cached
                if is_instrumental:
                    return self._to_match_info(match), None, True, "instrumental"
                if lyrics_data:
                    return self._to_match_info(match), lyrics_data, False, "cached"
        
        # Create metadata for search
        metadata = TrackMetadata(
            title=title,
            artist=artist,
            album=album,
            duration=duration_ms
        )
        
        # Search for match
        best_match = await search_service.auto_search(metadata, prefer_sources)
        
        if not best_match:
            return None, None, False, "no_match"
        
        # Get provider and fetch lyrics
        provider = search_service.get_provider(best_match.source)
        if not provider:
            logger.error(f"Provider not found: {best_match.source}")
            return None, None, False, "provider_error"
        
        try:
            lyrics_data, is_instrumental = await provider.fetch_lyrics(best_match)
            
            # Cache the result
            cache.set(title, artist, duration_ms, best_match, lyrics_data, is_instrumental)
            
            if is_instrumental:
                return self._to_match_info(best_match), None, True, "instrumental"
            
            if lyrics_data and lyrics_data.main:
                return self._to_match_info(best_match), lyrics_data, False, "matched"
            else:
                return self._to_match_info(best_match), None, False, "no_lyrics"
                
        except Exception as e:
            logger.error(f"Failed to fetch lyrics: {e}")
            return self._to_match_info(best_match), None, False, "fetch_error"
    
    def _to_match_info(self, result: SearchResult) -> MatchInfo:
        """Convert SearchResult to MatchInfo."""
        return MatchInfo(
            title=result.title,
            artists=result.artists,
            album=result.album,
            duration=result.duration,
            source=result.source,
            source_id=result.source_id,
            match_score=result.match_score
        )


# Global service instance
_lyric_service: Optional[LyricService] = None


def get_lyric_service() -> LyricService:
    """Get global lyric service instance."""
    global _lyric_service
    if _lyric_service is None:
        _lyric_service = LyricService()
    return _lyric_service
