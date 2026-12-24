"""
Lrclib.net Provider (L1).
"""

import logging
from typing import List, Optional, Tuple

import httpx

from ..core.codecs.lrc import parse_lrc
from ..core.models import LyricsData, SearchResult
from ..core.normalizer import align_tracks, is_instrumental_lyrics
from ..exceptions import ProviderUpstreamError
from .base import BaseProvider

logger = logging.getLogger(__name__)

_LRCLIB_BASE = "https://lrclib.net/api"


class LrclibProvider(BaseProvider):
    """Lrclib.net open lyrics database provider."""

    @property
    def source_name(self) -> str:
        return "Lrclib"

    @property
    def description(self) -> str:
        return "Lrclib.net - Open lyrics database"

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self._user_agent,
            "Accept": "application/json",
        }

    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        try:
            response = await self._client.get(
                f"{_LRCLIB_BASE}/search",
                params={"q": keyword},
                headers=self._headers(),
            )
            response.raise_for_status()
            candidates = response.json()
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                "Search HTTP error",
                status_code=e.response.status_code,
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderUpstreamError(self.source_name, f"Search transport/parse error: {e}") from e

        if not isinstance(candidates, list):
            return []

        results: List[SearchResult] = []
        for item in candidates:
            artist_name = item.get("artistName", "") or ""
            results.append(
                SearchResult(
                    source=self.source_name,
                    title=item.get("trackName", "") or "",
                    artists=[artist_name] if artist_name else [],
                    artist_string=artist_name,
                    album=item.get("albumName", "") or "",
                    duration=int((item.get("duration") or 0) * 1000),
                    source_id=str(item.get("id", "")),
                )
            )
        return results

    def _parse_response(self, lyric_json: dict) -> Tuple[Optional[LyricsData], bool]:
        if lyric_json.get("instrumental", False):
            return None, True

        content = lyric_json.get("syncedLyrics") or lyric_json.get("plainLyrics") or ""
        if not content:
            return None, False

        lyrics = LyricsData(main=parse_lrc(content))
        if is_instrumental_lyrics(lyrics, content):
            return None, True

        if not lyrics.main:
            return None, False

        return align_tracks(lyrics), False

    async def fetch_lyrics_by_id(
        self,
        source_id: str,
        *,
        title: str = "",
        duration_ms: int = 0,
    ) -> Tuple[Optional[LyricsData], bool]:
        if not source_id:
            return None, False

        try:
            response = await self._client.get(
                f"{_LRCLIB_BASE}/get/{source_id}",
                headers=self._headers(),
            )
            if response.status_code == 404:
                return None, False
            response.raise_for_status()
            return self._parse_response(response.json())
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                "Lyric fetch HTTP error",
                status_code=e.response.status_code,
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderUpstreamError(self.source_name, f"Lyric fetch transport/parse error: {e}") from e

    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        if result.source_id:
            lyrics, is_inst = await self.fetch_lyrics_by_id(result.source_id)
            if is_inst or lyrics is not None:
                return lyrics, is_inst

        if not (result.title and result.artists):
            return None, False

        try:
            response = await self._client.get(
                f"{_LRCLIB_BASE}/get",
                params={
                    "track_name": result.title,
                    "artist_name": result.artists[0],
                    "album_name": result.album or "",
                    "duration": str(result.duration // 1000) if result.duration > 0 else "",
                },
                headers=self._headers(),
            )
            if response.status_code == 404:
                return None, False
            response.raise_for_status()
            return self._parse_response(response.json())
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                "Exact lyric fetch HTTP error",
                status_code=e.response.status_code,
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderUpstreamError(
                self.source_name,
                f"Exact lyric fetch transport/parse error: {e}",
            ) from e
