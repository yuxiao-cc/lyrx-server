"""
Lrclib Provider
Ported from the original C++ lrclib_provider.cpp and lrclib_searcher.cpp implementations.
"""

import logging
from typing import List, Optional, Tuple

from .base_provider import BaseProvider
from ..models import SearchResult, LyricsData, TrackMetadata
from ..parsers import lrc_parser


logger = logging.getLogger(__name__)


class LrclibProvider(BaseProvider):
    """Lrclib.net lyrics provider."""
    
    @property
    def source_name(self) -> str:
        return "Lrclib"
    
    async def search(self, metadata: TrackMetadata) -> List[SearchResult]:
        """
        Search by track metadata.
        
        We construct a query from title and artist to find potential matches
        with IDs, which allows for more reliable fetching than exact metadata matching.
        """
        keyword = f"{metadata.title} {metadata.artist}".strip()
        return await self.search_keyword(keyword)
    
    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        """Search by keyword using Lrclib search API."""
        logger.info(f"[Lrclib] Keyword search for: {keyword}")
        
        try:
            client = await self.get_client()
            response = await client.get(
                "https://lrclib.net/api/search",
                params={"q": keyword},
                headers={
                    "User-Agent": "LyrX-Server/1.0 (Python)",
                    "Accept": "application/json"
                }
            )
            response.raise_for_status()
            
            candidates = response.json()
            
            if not candidates:
                logger.info("[Lrclib] No results found")
                return []
            
            results = []
            for item in candidates:
                result = SearchResult(
                    source=self.source_name,
                    title=item.get("trackName", ""),
                    album=item.get("albumName", ""),
                    duration=int(item.get("duration", 0) * 1000),  # seconds to ms
                    source_id=str(item.get("id", ""))
                )
                
                artist_name = item.get("artistName", "")
                result.artists = [artist_name] if artist_name else []
                result.artist_string = artist_name
                
                results.append(result)
            
            logger.info(f"[Lrclib] Found {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"[Lrclib] Search failed: {e}")
            return []
    
    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        """Fetch lyrics for a search result."""
        logger.info(f"[Lrclib] Fetching lyrics for: {result.title}")
        
        try:
            client = await self.get_client()
            
            # Try ID-based API first if we have a source_id
            if result.source_id:
                try:
                    response = await client.get(
                        f"https://lrclib.net/api/get/{result.source_id}",
                        headers={
                            "User-Agent": "LyrX-Server/1.0 (Python)",
                            "Accept": "application/json"
                        }
                    )
                    if response.status_code == 200:
                        return self._parse_lrclib_response(response.json())
                except Exception as e:
                    logger.debug(f"[Lrclib] ID-based fetch failed: {e}")
            
            # Fall back to exact match API
            if result.title and result.artists:
                response = await client.get(
                    "https://lrclib.net/api/get",
                    params={
                        "track_name": result.title,
                        "artist_name": result.artists[0] if result.artists else "",
                        "album_name": result.album or "",
                        "duration": str(result.duration // 1000) if result.duration > 0 else ""
                    },
                    headers={
                        "User-Agent": "LyrX-Server/1.0 (Python)",
                        "Accept": "application/json"
                    }
                )
                
                if response.status_code == 200:
                    return self._parse_lrclib_response(response.json())
                elif response.status_code == 404:
                    logger.info("[Lrclib] No lyrics found (404)")
            
            return None, False
            
        except Exception as e:
            logger.error(f"[Lrclib] Fetch lyrics failed: {e}")
            return None, False
    
    def _parse_lrclib_response(self, lyric_json: dict) -> Tuple[Optional[LyricsData], bool]:
        """Parse Lrclib API response."""
        # Check for instrumental
        if lyric_json.get("instrumental", False):
            logger.info("[Lrclib] Track is instrumental")
            return None, True
        
        # Get synced lyrics first, fallback to plain
        lrc_content = lyric_json.get("syncedLyrics", "")
        if not lrc_content:
            lrc_content = lyric_json.get("plainLyrics", "")
        
        if not lrc_content:
            logger.warning("[Lrclib] No lyric content in response")
            return None, False
        
        # Parse LRC
        lyrics_data = LyricsData()
        lyrics_data.main = lrc_parser.parse(lrc_content)
        
        if not lyrics_data.main:
            logger.warning("[Lrclib] Parser returned empty lyrics")
            return None, False
        
        logger.info(f"[Lrclib] Lyrics fetched successfully")
        return lyrics_data, False
