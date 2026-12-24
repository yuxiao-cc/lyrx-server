"""
Kugou Music Provider (L1).
Unifies Kugou song hash into SearchResult.source_id for stateless ID-based fetching.
"""

import logging
from typing import List, Optional, Tuple

import httpx

from ..core.codecs.krc import decrypt_krc, parse_krc
from ..core.models import LyricsData, SearchResult, TrackMetadata
from ..core.normalizer import align_tracks, is_instrumental_lyrics
from ..exceptions import ProviderUpstreamError
from .base import BaseProvider

logger = logging.getLogger(__name__)

_KUGOU_SEARCH_URL = "http://mobilecdn.kugou.com/api/v3/search/song"
_KUGOU_LYRIC_SEARCH_URL = "https://lyrics.kugou.com/search"
_KUGOU_LYRIC_DOWNLOAD_URL = "https://lyrics.kugou.com/download"


class KugouProvider(BaseProvider):
    """Kugou Music lyrics provider (KRC word-by-word + translation + romaji)."""

    @property
    def source_name(self) -> str:
        return "Kugou"

    @property
    def description(self) -> str:
        return "Kugou Music - Chinese music platform"

    async def search(self, metadata: TrackMetadata) -> List[SearchResult]:
        """
        Search Kugou by track metadata.

        Kugou's mobilecdn endpoint performs strict title-weighted matching on
        multi-word English queries, so concatenating 'title artist' often returns
        only bootlegs/covers whose title literally includes the artist name.
        Querying by title first avoids this; if no candidate matches the artist,
        fall back to 'title artist' for generic song titles.
        """
        title_results = await self.search_keyword(metadata.title.strip())
        if not metadata.artist.strip():
            return title_results

        artist_lower = metadata.artist.strip().lower()
        has_artist_hit = any(
            artist_lower in (r.artist_string or "").lower()
            or any(artist_lower in a.lower() for a in r.artists)
            for r in title_results
        )
        if has_artist_hit:
            return title_results

        combined = f"{metadata.title} {metadata.artist}".strip()
        combined_results = await self.search_keyword(combined)
        # Merge unique results by source_id while keeping title_results first
        seen = {r.source_id for r in title_results if r.source_id}
        merged = list(title_results)
        for item in combined_results:
            if not item.source_id or item.source_id not in seen:
                merged.append(item)
                if item.source_id:
                    seen.add(item.source_id)
        return merged

    async def search_keyword(self, keyword: str) -> List[SearchResult]:
        try:
            response = await self._client.get(
                _KUGOU_SEARCH_URL,
                params={
                    "format": "json",
                    "keyword": keyword,
                    "page": "1",
                    "pagesize": "20",
                    "showtype": "1",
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

        status = data.get("status")
        if status != 1:
            raise ProviderUpstreamError(self.source_name, "Search API error", upstream_code=status)

        songs = data.get("data", {}).get("info", []) or []
        results: List[SearchResult] = []
        for song in songs:
            singer_name = song.get("singername", "") or ""
            artists = [a.strip() for a in singer_name.split("、") if a.strip()]
            song_hash = str(song.get("hash", "") or "")
            results.append(
                SearchResult(
                    source=self.source_name,
                    title=song.get("songname", ""),
                    artists=artists,
                    artist_string=singer_name,
                    album=song.get("album_name", ""),
                    duration=int(song.get("duration", 0)) * 1000,
                    source_id=song_hash,
                    has_word_by_word=True,
                    custom_data={"hash": song_hash},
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
        song_hash = source_id.strip()
        if not song_hash:
            return None, False

        # Step 1: Resolve KRC lyric candidate by song hash
        try:
            search_resp = await self._client.get(
                _KUGOU_LYRIC_SEARCH_URL,
                params={
                    "ver": "1",
                    "man": "yes",
                    "client": "pc",
                    "keyword": title,
                    "duration": str(duration_ms),
                    "hash": song_hash,
                },
            )
            search_resp.raise_for_status()
            search_json = search_resp.json()
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                "Lyric candidate search HTTP error",
                status_code=e.response.status_code,
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderUpstreamError(
                self.source_name,
                f"Lyric candidate search transport/parse error: {e}",
            ) from e

        if search_json.get("status") != 200:
            raise ProviderUpstreamError(
                self.source_name,
                "Lyric candidate search error",
                upstream_code=search_json.get("status"),
            )

        candidates = search_json.get("candidates") or []
        if not candidates:
            return None, False

        best = candidates[0]
        lyric_id = best.get("id", "")
        access_key = best.get("accesskey", "")
        if not lyric_id or not access_key:
            return None, False

        # Step 2: Download KRC content
        try:
            dl_resp = await self._client.get(
                _KUGOU_LYRIC_DOWNLOAD_URL,
                params={
                    "ver": "1",
                    "client": "pc",
                    "id": lyric_id,
                    "accesskey": access_key,
                    "fmt": "krc",
                    "charset": "utf8",
                },
            )
            dl_resp.raise_for_status()
            dl_json = dl_resp.json()
        except httpx.HTTPStatusError as e:
            raise ProviderUpstreamError(
                self.source_name,
                "Lyric download HTTP error",
                status_code=e.response.status_code,
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise ProviderUpstreamError(
                self.source_name,
                f"Lyric download transport/parse error: {e}",
            ) from e

        if dl_json.get("status") != 200:
            raise ProviderUpstreamError(
                self.source_name,
                "Lyric download error",
                upstream_code=dl_json.get("status"),
            )

        encrypted_content = dl_json.get("content", "")
        if not encrypted_content:
            return None, False

        decrypted = decrypt_krc(encrypted_content)
        if not decrypted:
            return None, False

        lyrics = parse_krc(decrypted)
        if is_instrumental_lyrics(lyrics, decrypted):
            return None, True

        if not lyrics.main:
            return None, False

        return align_tracks(lyrics), False

    async def fetch_lyrics(self, result: SearchResult) -> Tuple[Optional[LyricsData], bool]:
        song_hash = result.source_id or str(result.custom_data.get("hash", ""))
        return await self.fetch_lyrics_by_id(
            song_hash,
            title=result.title,
            duration_ms=result.duration,
        )
