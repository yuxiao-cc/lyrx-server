"""
QQ Music Provider (L1).
Includes verified musicu.fcg `comm` client metadata and post-decryption normalization.
"""

import logging
from typing import List, Optional, Tuple

import httpx

from ..core.codecs.qrc import (
    decrypt_qrc,
    extract_qrc_cdata,
    extract_qrc_xml_content,
    parse_qrc,
)
from ..core.models import LyricsData, SearchResult
from ..core.normalizer import align_tracks, is_instrumental_lyrics
from ..exceptions import ProviderUpstreamError
from .base import BaseProvider

logger = logging.getLogger(__name__)

_QQ_SEARCH_URL = "https://u.y.qq.com/cgi-bin/musicu.fcg"
_QQ_LYRIC_URL = "https://c.y.qq.com/qqmusic/fcgi-bin/lyric_download.fcg"
_QQ_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class QQMusicProvider(BaseProvider):
    """QQ Music lyrics provider (QRC word-by-word + LRC fallback)."""

    @property
    def source_name(self) -> str:
        return "QQMusic"

    @property
    def description(self) -> str:
        return "QQ Music - Chinese music platform"

    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        payload = {
            "comm": {
                "g_tk": 5381,
                "uin": "0",
                "format": "json",
                "inCharset": "utf-8",
                "outCharset": "utf-8",
                "notice": 0,
                "platform": "h5",
                "needNewCode": 1,
                "ct": 23,
                "cv": 0,
            },
            "req_1": {
                "method": "DoSearchForQQMusicDesktop",
                "module": "music.search.SearchCgiService",
                "param": {
                    "grp": 1,
                    "num_per_page": 20,
                    "page_num": 1,
                    "query": keyword,
                    "search_type": 0,
                },
            },
        }

        try:
            response = await self._client.post(
                _QQ_SEARCH_URL,
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "Referer": "https://y.qq.com/",
                    "User-Agent": _QQ_BROWSER_UA,
                },
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                "Search HTTP error",
                status_code=e.response.status_code,
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderUpstreamError(self.source_name, f"Search transport/parse error: {e}") from e

        top_code = data.get("code", -1)
        req1 = data.get("req_1", {})
        req1_code = req1.get("code", -1)
        if top_code != 0 or req1_code != 0:
            raise ProviderUpstreamError(
                self.source_name,
                "musicu.fcg search rejected",
                upstream_code=req1_code if req1_code != 0 else top_code,
            )

        songs = req1.get("data", {}).get("body", {}).get("song", {}).get("list", [])
        results: List[SearchResult] = []
        for song in songs:
            singers = song.get("singer", []) or []
            artists = [s.get("name", "") for s in singers if s.get("name")]
            album_obj = song.get("album") or {}
            results.append(
                SearchResult(
                    source=self.source_name,
                    title=song.get("title", ""),
                    artists=artists,
                    artist_string=", ".join(artists),
                    album=album_obj.get("name", ""),
                    duration=int(song.get("interval", 0)) * 1000,
                    source_id=str(song.get("id", "")),
                    has_word_by_word=True,
                )
            )
        return results

    def _decode_response(self, response_text: str) -> Tuple[Optional[LyricsData], bool]:
        main_hex, trans_hex, roma_hex = extract_qrc_cdata(response_text)
        if not main_hex:
            return None, False

        dec_main = decrypt_qrc(main_hex)
        if not dec_main:
            return None, False

        dec_trans = decrypt_qrc(trans_hex) if trans_hex else ""
        dec_roma = decrypt_qrc(roma_hex) if roma_hex else ""

        main_lrc = extract_qrc_xml_content(dec_main)
        trans_lrc = extract_qrc_xml_content(dec_trans or "")
        roma_lrc = extract_qrc_xml_content(dec_roma or "")

        if not main_lrc:
            return None, False

        lyrics = parse_qrc(main_lrc, trans_lrc, roma_lrc)
        if is_instrumental_lyrics(lyrics, main_lrc):
            return None, True

        if not lyrics.main:
            return None, False

        return align_tracks(lyrics), False

    async def _post_lyric_download(self, source_id: str, lrctype: str) -> str:
        try:
            response = await self._client.post(
                _QQ_LYRIC_URL,
                data={
                    "version": "15",
                    "miniversion": "82",
                    "lrctype": lrctype,
                    "musicid": source_id,
                },
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Referer": "https://y.qq.com",
                    "User-Agent": _QQ_BROWSER_UA,
                },
            )
            response.raise_for_status()
            return response.text
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                f"Lyric fetch HTTP error (lrctype={lrctype})",
                status_code=e.response.status_code,
            ) from e
        except httpx.HTTPError as e:
            raise ProviderUpstreamError(
                self.source_name,
                f"Lyric fetch transport error (lrctype={lrctype}): {e}",
            ) from e

    async def fetch_lyrics_by_id(
        self,
        source_id: str,
        *,
        title: str = "",
        duration_ms: int = 0,
    ) -> Tuple[Optional[LyricsData], bool]:
        if not source_id:
            return None, False

        # 1. Try QRC (lrctype=4)
        qrc_text = await self._post_lyric_download(source_id, "4")
        lyrics, is_inst = self._decode_response(qrc_text)
        if is_inst:
            return None, True
        if lyrics is not None:
            return lyrics, False

        # 2. Fallback to standard LRC (lrctype=0)
        lrc_text = await self._post_lyric_download(source_id, "0")
        return self._decode_response(lrc_text)
