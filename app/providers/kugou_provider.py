"""
Kugou Music Provider
Ported from the original C++ kugou_provider.cpp and kugou_searcher.cpp implementations.
"""

import logging
from typing import List, Optional, Tuple

from .base_provider import BaseProvider
from ..models import SearchResult, LyricsData, TrackMetadata
from ..decrypters import krc_decrypter
from ..parsers import krc_parser


logger = logging.getLogger(__name__)


class KugouProvider(BaseProvider):
    """Kugou Music lyrics provider."""
    
    @property
    def source_name(self) -> str:
        return "Kugou"
    
    async def search(self, metadata: TrackMetadata) -> List[SearchResult]:
        """Search by track metadata."""
        keyword = f"{metadata.title} {metadata.artist}".strip()
        return await self.search_keyword(keyword)
    
    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        """Search by keyword."""
        logger.info(f"[Kugou] Searching for: {keyword}")
        
        try:
            client = await self.get_client()
            response = await client.get(
                "http://mobilecdn.kugou.com/api/v3/search/song",
                params={
                    "format": "json",
                    "keyword": keyword,
                    "page": "1",
                    "pagesize": "20",
                    "showtype": "1"
                }
            )
            response.raise_for_status()
            
            result_json = response.json()
            
            if result_json.get("status") != 1:
                logger.warning("[Kugou] API status not OK")
                return []
            
            songs = result_json.get("data", {}).get("info", [])
            
            if not songs:
                logger.info("[Kugou] No songs found")
                return []
            
            results = []
            for song in songs:
                result = SearchResult(
                    source=self.source_name,
                    title=song.get("songname", ""),
                    album=song.get("album_name", ""),
                    duration=song.get("duration", 0) * 1000,  # seconds to ms
                    has_word_by_word=True
                )
                
                # Parse artist info - Kugou uses '、' as separator
                singer_name = song.get("singername", "")
                result.artists = singer_name.split("、") if singer_name else []
                result.artist_string = singer_name
                
                # Store hash in custom_data for lyrics fetching
                result.custom_data["hash"] = song.get("hash", "")
                
                results.append(result)
            
            logger.info(f"[Kugou] Found {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"[Kugou] Search failed: {e}")
            return []
    
    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        """Fetch lyrics for a search result."""
        logger.info(f"[Kugou] Fetching lyrics for: {result.title}")
        
        song_hash = result.custom_data.get("hash", "")
        if not song_hash:
            logger.error("[Kugou] No hash provided")
            return None, False
        
        try:
            client = await self.get_client()
            
            # Step 1: Search for lyric candidates
            logger.debug(f"[Kugou] Step 1: Searching lyric candidates with hash: {song_hash}")
            
            search_response = await client.get(
                "https://lyrics.kugou.com/search",
                params={
                    "ver": "1",
                    "man": "yes",
                    "client": "pc",
                    "keyword": result.title,
                    "duration": str(result.duration),
                    "hash": song_hash
                }
            )
            search_response.raise_for_status()
            
            search_json = search_response.json()
            
            if search_json.get("status") != 200:
                logger.warning("[Kugou] Lyric search failed")
                return None, False
            
            candidates = search_json.get("candidates", [])
            if not candidates:
                logger.info("[Kugou] No lyric candidates found")
                return None, False
            
            # Step 2: Download lyrics
            best_candidate = candidates[0]
            lyric_id = best_candidate.get("id", "")
            access_key = best_candidate.get("accesskey", "")
            
            logger.debug(f"[Kugou] Step 2: Downloading lyrics with ID: {lyric_id}")
            
            download_response = await client.get(
                "https://lyrics.kugou.com/download",
                params={
                    "ver": "1",
                    "client": "pc",
                    "id": lyric_id,
                    "accesskey": access_key,
                    "fmt": "krc",
                    "charset": "utf8"
                }
            )
            download_response.raise_for_status()
            
            download_json = download_response.json()
            
            if download_json.get("status") != 200:
                logger.warning("[Kugou] Lyric download failed")
                return None, False
            
            encrypted_content = download_json.get("content", "")
            if not encrypted_content:
                logger.warning("[Kugou] Empty lyric content")
                return None, False
            
            # Decrypt KRC
            decrypted = krc_decrypter.decrypt_lyrics(encrypted_content)
            if not decrypted:
                logger.warning("[Kugou] KRC decryption failed")
                return None, False
            
            # Parse KRC
            lyrics_data = krc_parser.parse(decrypted)
            
            # Check for instrumental
            if lyrics_data.main:
                first_line = lyrics_data.main[0].plain_text.strip()
                if first_line.startswith("纯音乐"):
                    logger.info("[Kugou] Detected instrumental track")
                    return None, True
            
            if not lyrics_data.main:
                logger.warning("[Kugou] Parser returned empty lyrics")
                return None, False
            
            logger.info(f"[Kugou] Lyrics fetched successfully")
            return lyrics_data, False
            
        except Exception as e:
            logger.error(f"[Kugou] Fetch lyrics failed: {e}")
            return None, False
