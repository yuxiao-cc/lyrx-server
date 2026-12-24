"""
Netease Cloud Music Provider (L1).
"""

import logging
from typing import List, Optional, Tuple

import httpx

from ..core.codecs.aes import eapi_encrypt
from ..core.codecs.lrc import parse_lrc
from ..core.codecs.yrc import parse_yrc
from ..core.models import LyricsData, SearchResult
from ..core.normalizer import align_tracks, is_instrumental_lyrics
from ..exceptions import ProviderUpstreamError
from .base import BaseProvider

logger = logging.getLogger(__name__)

_NETEASE_SEARCH_URL = "https://interface.music.163.com/eapi/cloudsearch/pc"
_NETEASE_LYRIC_URL = "https://interface3.music.163.com/eapi/song/lyric/v1"
_NETEASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 9; PCT-AL10) AppleWebKit/537.36",
    "Referer": "https://music.163.com/",
    "Content-Type": "application/x-www-form-urlencoded",
}


class NeteaseProvider(BaseProvider):
    """Netease Cloud Music lyrics provider (YRC word-by-word + LRC fallback)."""

    @property
    def source_name(self) -> str:
        return "Netease"

    @property
    def description(self) -> str:
        return "Netease Cloud Music - Chinese music platform"

    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        encrypted_body = eapi_encrypt(
            "/api/cloudsearch/pc",
            {
                "s": keyword,
                "type": "1",
                "limit": "20",
                "offset": "0",
                "total": "true",
                "header": {"os": "android"},
            },
        )

        try:
            response = await self._client.post(
                _NETEASE_SEARCH_URL,
                content=encrypted_body,
                headers=_NETEASE_HEADERS,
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

        code = data.get("code")
        if code != 200:
            raise ProviderUpstreamError(self.source_name, "Search API error", upstream_code=code)

        songs = data.get("result", {}).get("songs", []) or []
        results: List[SearchResult] = []
        for song in songs:
            artists = [a.get("name", "") for a in (song.get("ar") or []) if a.get("name")]
            album_obj = song.get("al") or {}
            results.append(
                SearchResult(
                    source=self.source_name,
                    title=song.get("name", ""),
                    artists=artists,
                    artist_string=", ".join(artists),
                    album=album_obj.get("name", ""),
                    duration=int(song.get("dt", 0)),
                    source_id=str(song.get("id", "")),
                    has_word_by_word=True,
                    has_translation=bool(song.get("tns")),
                )
            )
        return results

    async def fetch_lyrics_by_id(
        self,
        source_id: str,
        *,
        title: str = "",
        duration_ms: int = 0,
    ) -> Tuple[Optional[LyricsData], bool]:
        if not source_id:
            return None, False

        encrypted_body = eapi_encrypt(
            "/api/song/lyric/v1",
            {
                "id": source_id,
                "lv": "0",
                "kv": "0",
                "tv": "0",
                "yv": "1",
                "ytv": "1",
                "header": {"os": "android"},
            },
        )

        try:
            response = await self._client.post(
                _NETEASE_LYRIC_URL,
                content=encrypted_body,
                headers=_NETEASE_HEADERS,
            )
            response.raise_for_status()
            lyric_data = response.json()
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                "Lyric fetch HTTP error",
                status_code=e.response.status_code,
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderUpstreamError(self.source_name, f"Lyric fetch transport/parse error: {e}") from e

        code = lyric_data.get("code", 200)
        if code != 200:
            raise ProviderUpstreamError(self.source_name, "Lyric API error", upstream_code=code)

        if lyric_data.get("pureMusic"):
            return None, True

        lyrics = LyricsData()
        yrc_raw = (lyric_data.get("yrc") or {}).get("lyric") or ""
        lrc_raw = (lyric_data.get("lrc") or {}).get("lyric") or ""
        tlyric_raw = (lyric_data.get("tlyric") or {}).get("lyric") or ""
        romalrc_raw = (lyric_data.get("yromalrc") or {}).get("lyric") or ""

        if yrc_raw:
            lyrics.main = parse_yrc(yrc_raw)
        if not lyrics.main and lrc_raw:
            lyrics.main = parse_lrc(lrc_raw)
        if tlyric_raw:
            lyrics.translation = parse_lrc(tlyric_raw)
        if romalrc_raw:
            lyrics.romaji = parse_lrc(romalrc_raw)

        if is_instrumental_lyrics(lyrics, lrc_raw or yrc_raw):
            return None, True

        if not lyrics.main:
            return None, False

        return align_tracks(lyrics), False
