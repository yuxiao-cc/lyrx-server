"""
QQ Music Provider
Ported from the original C++ qq_provider.cpp and qqmusic_searcher.cpp implementations.
"""

import re
import json
import logging
from typing import List, Optional, Tuple

from .base_provider import BaseProvider
from ..models import SearchResult, LyricsData, TrackMetadata
from ..decrypters import qrc_decrypter
from ..parsers import qrc_parser


logger = logging.getLogger(__name__)


class QQMusicProvider(BaseProvider):
    """QQ Music lyrics provider."""
    
    @property
    def source_name(self) -> str:
        return "QQMusic"
    
    async def search(self, metadata: TrackMetadata) -> List[SearchResult]:
        """Search by track metadata."""
        keyword = f"{metadata.title} {metadata.artist}".strip()
        return await self.search_keyword(keyword)
    
    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        """Search by keyword."""
        logger.info(f"[QQMusic] Searching for: {keyword}")
        
        # Build search request
        param = {
            "num_per_page": 20,
            "page_num": 1,
            "query": keyword,
            "search_type": 0
        }
        
        module = {
            "method": "DoSearchForQQMusicDesktop",
            "module": "music.search.SearchCgiService",
            "param": param
        }
        
        data = {"req_1": module}
        
        try:
            client = await self.get_client()
            response = await client.post(
                "https://u.y.qq.com/cgi-bin/musicu.fcg",
                json=data,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            
            result_json = response.json()
            songs = (result_json.get("req_1", {})
                     .get("data", {})
                     .get("body", {})
                     .get("song", {})
                     .get("list", []))
            
            if not songs:
                logger.info("[QQMusic] No songs found")
                return []
            
            results = []
            for song in songs:
                result = SearchResult(
                    source=self.source_name,
                    title=song.get("title", ""),
                    duration=song.get("interval", 0) * 1000,  # seconds to ms
                    source_id=str(song.get("id", "")),
                    has_word_by_word=True
                )
                
                # Parse artist info
                singers = song.get("singer", [])
                result.artists = [s.get("name", "") for s in singers]
                result.artist_string = ", ".join(result.artists)
                
                # Parse album info
                album = song.get("album", {})
                result.album = album.get("name", "") if album else ""
                
                results.append(result)
            
            logger.info(f"[QQMusic] Found {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"[QQMusic] Search failed: {e}")
            return []
    
    def _extract_lyrics(self, response_text: str, is_qrc: bool = True) -> Optional[LyricsData]:
        """Extract and parse lyrics from response text."""
        # Extract encrypted content using regex
        main_match = re.search(r'<content[^>]*><!\[CDATA\[(.*?)\]\]></content>', response_text, re.DOTALL)
        trans_match = re.search(r'<contentts[^>]*><!\[CDATA\[(.*?)\]\]></contentts>', response_text, re.DOTALL)
        roma_match = re.search(r'<contentroma[^>]*><!\[CDATA\[(.*?)\]\]></contentroma>', response_text, re.DOTALL)
        
        if not main_match or not main_match.group(1):
            logger.warning("[QQMusic] Failed to extract encrypted content")
            return None
        
        encrypted_main = main_match.group(1)
        encrypted_trans = trans_match.group(1) if trans_match else ""
        encrypted_roma = roma_match.group(1) if roma_match else ""
        
        # Check for instrumental marker
        if qrc_decrypter.is_instrumental_marker(encrypted_main):
            logger.info("[QQMusic] Detected instrumental track")
            # Return empty lyrics data to signal instrumental? 
            # Or handle outside. For now return None but log it.
            # Ideally verify_qq_decryption logic implies we should handle it.
            return None

        # Decrypt lyrics
        decrypted_main = qrc_decrypter.decrypt_lyrics(encrypted_main)
        decrypted_trans = qrc_decrypter.decrypt_lyrics(encrypted_trans) if encrypted_trans else ""
        decrypted_roma = qrc_decrypter.decrypt_lyrics(encrypted_roma) if encrypted_roma else ""
        
        if not decrypted_main:
            logger.warning("[QQMusic] Decryption failed")
            return None
        
        # Extract final LRC from XML
        def extract_lrc_content(xml_text: str) -> str:
            if not xml_text:
                return ""
            match = re.search(r'<Lyric_1[^>]*?LyricContent="([^"]*)"', xml_text)
            return match.group(1) if match else xml_text
        
        main_lrc = extract_lrc_content(decrypted_main)
        trans_lrc = extract_lrc_content(decrypted_trans)
        roma_lrc = extract_lrc_content(decrypted_roma)
        
        if not main_lrc:
            logger.warning("[QQMusic] Empty main lyrics after extraction")
            return None
        
        # Parse lyrics
        lyrics_data = qrc_parser.parse(main_lrc, trans_lrc, roma_lrc)
        
        if not lyrics_data.main:
            logger.warning("[QQMusic] Parser returned empty lyrics")
            return None
            
        return lyrics_data

    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        """Fetch lyrics for a search result."""
        logger.info(f"[QQMusic] Fetching lyrics for: {result.title} (ID: {result.source_id})")
        
        if not result.source_id:
            logger.error("[QQMusic] No source ID provided")
            return None, False
        
        try:
            client = await self.get_client()
            
            # 1. Try fetching QRC (lrctype=4)
            try:
                qrc_response = await client.post(
                    "https://c.y.qq.com/qqmusic/fcgi-bin/lyric_download.fcg",
                    data={
                        "version": "15",
                        "miniversion": "82",
                        "lrctype": "4",
                        "musicid": result.source_id
                    },
                    headers={
                        "Content-Type": "application/x-www-form-urlencoded",
                        "Referer": "https://y.qq.com"
                    }
                )
                qrc_response.raise_for_status()
                
                # Check for instrumental marker in QRC response (before full extraction)
                main_match = re.search(r'<content[^>]*><!\[CDATA\[(.*?)\]\]></content>', qrc_response.text, re.DOTALL)
                if main_match and qrc_decrypter.is_instrumental_marker(main_match.group(1)):
                     return None, True

                lyrics_data = self._extract_lyrics(qrc_response.text, is_qrc=True)
                if lyrics_data:
                    logger.info(f"[QQMusic] QRC lyrics fetched successfully")
                    return lyrics_data, False
            except Exception as e:
                logger.warning(f"[QQMusic] QRC fetch failed: {e}")

            # 2. If QRC failed, try LRC (lrctype=0)
            logger.info(f"[QQMusic] QRC failed, trying LRC fallback for ID: {result.source_id}")
            lrc_response = await client.post(
                "https://c.y.qq.com/qqmusic/fcgi-bin/lyric_download.fcg",
                data={
                    "version": "15",
                    "miniversion": "82",
                    "lrctype": "0",
                    "musicid": result.source_id
                },
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Referer": "https://y.qq.com"
                }
            )
            lrc_response.raise_for_status()
            
            lyrics_data = self._extract_lyrics(lrc_response.text, is_qrc=False)
            
            if lyrics_data:
                logger.info(f"[QQMusic] LRC fallback successful")
                return lyrics_data, False
            
            return None, False
            
        except Exception as e:
            logger.error(f"[QQMusic] Fetch lyrics failed: {e}")
            return None, False
