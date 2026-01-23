"""
Netease Music Provider
Ported from the original C++ netease_provider.cpp and netease_searcher.cpp implementations.
"""

import logging
from typing import List, Optional, Tuple

from .base_provider import BaseProvider
from ..models import SearchResult, LyricsData, TrackMetadata
from ..crypto.netease_crypto import eapi_encrypt
from ..parsers import yrc_parser, lrc_parser


logger = logging.getLogger(__name__)


class NeteaseProvider(BaseProvider):
    """Netease Music lyrics provider."""
    
    @property
    def source_name(self) -> str:
        return "Netease"
    
    async def search(self, metadata: TrackMetadata) -> List[SearchResult]:
        """Search by track metadata."""
        keyword = f"{metadata.title} {metadata.artist}".strip()
        return await self.search_keyword(keyword)
    
    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        """Search by keyword."""
        logger.info(f"[Netease] Searching for: {keyword}")
        
        # Build EAPI request
        eapi_url = "/api/cloudsearch/pc"
        data = {
            "s": keyword,
            "type": "1",
            "limit": "20",
            "offset": "0",
            "total": "true",
            "header": {"os": "android"}
        }
        
        encrypted_body = eapi_encrypt(eapi_url, data)
        
        try:
            client = await self.get_client()
            response = await client.post(
                "https://interface.music.163.com/eapi/cloudsearch/pc",
                content=encrypted_body,
                headers={
                    "User-Agent": "Mozilla/5.0 (Linux; Android 9; PCT-AL10) AppleWebKit/537.36",
                    "Referer": "https://music.163.com/",
                    "Content-Type": "application/x-www-form-urlencoded"
                }
            )
            response.raise_for_status()
            
            result_json = response.json()
            
            if result_json.get("code") != 200:
                logger.warning(f"[Netease] API error: {result_json.get('code')}")
                return []
            
            songs = result_json.get("result", {}).get("songs", [])
            
            if not songs:
                logger.info("[Netease] No songs found")
                return []
            
            results = []
            for song in songs:
                result = SearchResult(
                    source=self.source_name,
                    title=song.get("name", ""),
                    duration=song.get("dt", 0),  # Already in ms
                    source_id=str(song.get("id", "")),
                    has_word_by_word=True
                )
                
                # Parse album info
                album = song.get("al", {})
                result.album = album.get("name", "") if album else ""
                
                # Parse artist info
                artists = song.get("ar", [])
                result.artists = [a.get("name", "") for a in artists]
                result.artist_string = ", ".join(result.artists)
                
                # Check for translation
                tns = song.get("tns", [])
                if tns:
                    result.has_translation = True
                
                results.append(result)
            
            logger.info(f"[Netease] Found {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"[Netease] Search failed: {e}")
            return []
    
    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        """Fetch lyrics for a search result."""
        logger.info(f"[Netease] Fetching lyrics for: {result.title} (ID: {result.source_id})")
        
        if not result.source_id:
            logger.error("[Netease] No source ID provided")
            return None, False
        
        # Build EAPI request
        eapi_url = "/api/song/lyric/v1"
        data = {
            "id": result.source_id,
            "lv": "0",
            "kv": "0",
            "tv": "0",
            "yv": "1",
            "ytv": "1",
            "header": {"os": "android"}
        }
        
        encrypted_body = eapi_encrypt(eapi_url, data)
        
        try:
            client = await self.get_client()
            response = await client.post(
                "https://interface3.music.163.com/eapi/song/lyric/v1",
                content=encrypted_body,
                headers={
                    "User-Agent": "Mozilla/5.0 (Linux; Android 9; PCT-AL10) AppleWebKit/537.36",
                    "Referer": "https://music.163.com/",
                    "Content-Type": "application/x-www-form-urlencoded"
                }
            )
            response.raise_for_status()
            
            lyric_data = response.json()
            
            lyrics_result = LyricsData()
            
            # Parse YRC (word-by-word) if available
            yrc = lyric_data.get("yrc", {})
            if yrc and yrc.get("lyric"):
                lyrics_result.main = yrc_parser.parse(yrc["lyric"])
            
            # Fallback to LRC if no YRC
            if not lyrics_result.main:
                lrc = lyric_data.get("lrc", {})
                if lrc and lrc.get("lyric"):
                    lyrics_result.main = lrc_parser.parse(lrc["lyric"])
            
            # Parse translation
            tlyric = lyric_data.get("tlyric", {})
            if tlyric and tlyric.get("lyric"):
                lyrics_result.translation = lrc_parser.parse(tlyric["lyric"])
            
            # Parse romaji
            yromalrc = lyric_data.get("yromalrc", {})
            if yromalrc and yromalrc.get("lyric"):
                lyrics_result.romaji = lrc_parser.parse(yromalrc["lyric"])
            
            # Check for instrumental
            if lyrics_result.main:
                first_line = lyrics_result.main[0].plain_text.strip()
                if first_line.startswith("纯音乐"):
                    logger.info("[Netease] Detected instrumental track")
                    return None, True
            
            if not lyrics_result.main:
                logger.warning("[Netease] No lyrics found")
                return None, False
            
            logger.info(f"[Netease] Lyrics fetched successfully")
            return lyrics_result, False
            
        except Exception as e:
            logger.error(f"[Netease] Fetch lyrics failed: {e}")
            return None, False
