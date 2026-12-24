"""
LyrxClient (L2 Pure Library Facade).

Provides framework-free async access to:
- Bounded concurrent multi-provider search (asyncio.gather)
- Weighted candidate selection (match score + word-by-word + source priority)
- Direct stateless lyrics fetch by (source, source_id)
- Two-tier local cache (Memory TTLCache + SQLite) with in-flight Singleflight deduplication
"""

import asyncio
import logging
from typing import Dict, List, Optional, Sequence, Tuple

import httpx

from .cache import CacheBackend, TieredLocalCache, make_id_cache_key, make_track_cache_key
from .core.matcher import calculate_score
from .core.models import LyricResult, MatchInfo, SearchResult, TrackMetadata
from .exceptions import ProviderUpstreamError, UnknownProviderError
from .providers import BaseProvider, create_providers
from .settings import LyrxSettings

logger = logging.getLogger(__name__)


class LyrxClient:
    """Async multi-platform lyrics client usable as a standalone library or behind an HTTP shell."""

    def __init__(
        self,
        settings: Optional[LyrxSettings] = None,
        *,
        http_client: Optional[httpx.AsyncClient] = None,
        cache: Optional[CacheBackend] = None,
    ):
        self.settings = settings or LyrxSettings()
        self._owns_http_client = http_client is None
        self._http_client = http_client or httpx.AsyncClient(
            timeout=self.settings.request_timeout,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
        self._owns_cache = cache is None
        self.cache: CacheBackend = cache or TieredLocalCache(
            max_size=self.settings.cache_max_size,
            ttl=self.settings.cache_ttl,
            db_path=self.settings.cache_db_path,
        )
        self._providers: Dict[str, BaseProvider] = create_providers(
            client=self._http_client,
            user_agent=self.settings.user_agent,
        )
        self._inflight: Dict[str, asyncio.Future[LyricResult]] = {}

    async def __aenter__(self) -> "LyrxClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def close(self) -> None:
        if self._owns_http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
        if self._owns_cache:
            self.cache.close()

    def list_sources(self) -> List[Dict[str, str]]:
        """Return metadata for all registered lyric providers."""
        return [
            {"name": p.source_name, "description": p.description}
            for p in self._providers.values()
        ]

    def _resolve_sources(self, sources: Optional[Sequence[str]]) -> List[str]:
        requested = list(sources) if sources else list(self.settings.default_source_priority)
        resolved: List[str] = []
        for name in requested:
            if name in self._providers and name not in resolved:
                resolved.append(name)
            elif name not in self._providers:
                logger.warning("Ignoring unknown provider: %s", name)
        return resolved

    async def search(
        self,
        keyword: str,
        sources: Optional[Sequence[str]] = None,
    ) -> List[SearchResult]:
        """Concurrently search all specified providers and return results sorted by score."""
        if not keyword or not keyword.strip():
            return []

        target_sources = self._resolve_sources(sources)
        if not target_sources:
            return []

        tasks = [self._providers[name].search_keyword(keyword.strip()) for name in target_sources]
        raw_outcomes = await asyncio.gather(*tasks, return_exceptions=True)

        all_results: List[SearchResult] = []
        for src_name, outcome in zip(target_sources, raw_outcomes):
            if isinstance(outcome, ProviderUpstreamError):
                logger.warning("Provider search error: %s", outcome)
                continue
            if isinstance(outcome, Exception):
                logger.error("Unexpected provider search failure (%s): %s", src_name, outcome)
                continue
            all_results.extend(outcome)

        dummy = TrackMetadata(title=keyword.strip())
        for item in all_results:
            calculate_score(dummy, item)

        all_results.sort(key=lambda r: r.match_score, reverse=True)
        return all_results

    async def get_lyrics_by_id(
        self,
        source: str,
        source_id: str,
        *,
        title: str = "",
        artist: str = "",
        album: str = "",
        duration_ms: int = 0,
        force_refresh: bool = False,
    ) -> LyricResult:
        """Directly fetch lyrics from a specific provider by its canonical source_id."""
        provider = self._providers.get(source)
        if provider is None:
            raise UnknownProviderError(source)

        if not source_id or not source_id.strip():
            return LyricResult(ok=False, message="invalid_request")

        cache_key = make_id_cache_key(source, source_id.strip())
        if not force_refresh:
            cached = self.cache.get(cache_key)
            if cached is not None:
                match_info, lyrics_data, is_inst = cached
                if is_inst:
                    return LyricResult(ok=True, message="instrumental", match=match_info, instrumental=True)
                if lyrics_data is not None:
                    return LyricResult(ok=True, message="cached", match=match_info, lyrics=lyrics_data)

        artists = [a.strip() for a in artist.split(",") if a.strip()] if artist else []
        match_info = MatchInfo(
            title=title or source_id,
            artists=artists,
            album=album,
            duration=duration_ms,
            source=source,
            source_id=source_id.strip(),
            match_score=1.0,
        )

        try:
            lyrics_data, is_inst = await provider.fetch_lyrics_by_id(
                source_id.strip(),
                title=title,
                duration_ms=duration_ms,
            )
        except ProviderUpstreamError as e:
            logger.warning("Direct lyric fetch upstream error: %s", e)
            return LyricResult(ok=False, message="fetch_error", match=match_info)

        if is_inst:
            self.cache.set(cache_key, (match_info, None, True))
            return LyricResult(ok=True, message="instrumental", match=match_info, instrumental=True)

        if lyrics_data and lyrics_data.main:
            self.cache.set(cache_key, (match_info, lyrics_data, False))
            return LyricResult(ok=True, message="matched", match=match_info, lyrics=lyrics_data)

        return LyricResult(ok=True, message="no_lyrics", match=match_info)

    async def get_lyrics(
        self,
        title: str,
        artist: str = "",
        album: str = "",
        duration_ms: int = 0,
        *,
        force_refresh: bool = False,
        prefer_sources: Optional[Sequence[str]] = None,
    ) -> LyricResult:
        """
        Fetch best-matching lyrics across preferred providers using concurrent
        search, weighted candidate ranking, two-tier caching, and Singleflight dedup.
        """
        if not title or not title.strip():
            return LyricResult(ok=False, message="invalid_request")

        target_sources = self._resolve_sources(prefer_sources)
        if not target_sources:
            return LyricResult(ok=False, message="no_match")

        cache_key = make_track_cache_key(title, artist, duration_ms, target_sources)
        if not force_refresh:
            cached = self.cache.get(cache_key)
            if cached is not None:
                match_info, lyrics_data, is_inst = cached
                if is_inst:
                    return LyricResult(ok=True, message="instrumental", match=match_info, instrumental=True)
                if lyrics_data is not None:
                    return LyricResult(ok=True, message="cached", match=match_info, lyrics=lyrics_data)

        # Singleflight deduplication for concurrent identical requests
        if not force_refresh and cache_key in self._inflight:
            return await asyncio.shield(self._inflight[cache_key])

        loop = asyncio.get_running_loop()
        future: asyncio.Future[LyricResult] = loop.create_future()
        if not force_refresh:
            self._inflight[cache_key] = future

        try:
            result = await self._fetch_best_lyrics(
                metadata=TrackMetadata(
                    title=title.strip(),
                    artist=artist.strip(),
                    album=album.strip(),
                    duration=duration_ms,
                ),
                target_sources=target_sources,
                cache_key=cache_key,
            )
            if not future.done():
                future.set_result(result)
            return result
        except Exception as e:
            if not future.done():
                future.set_exception(e)
            raise
        finally:
            if not force_refresh and self._inflight.get(cache_key) is future:
                self._inflight.pop(cache_key, None)

    async def _fetch_best_lyrics(
        self,
        *,
        metadata: TrackMetadata,
        target_sources: List[str],
        cache_key: str,
    ) -> LyricResult:
        tasks = [self._providers[name].search(metadata) for name in target_sources]
        raw_outcomes = await asyncio.gather(*tasks, return_exceptions=True)

        priority_rank = {name: idx for idx, name in enumerate(target_sources)}
        qualified: List[Tuple[SearchResult, int]] = []

        for src_name, outcome in zip(target_sources, raw_outcomes):
            if isinstance(outcome, ProviderUpstreamError):
                logger.warning("Auto-search upstream error: %s", outcome)
                continue
            if isinstance(outcome, Exception):
                logger.error("Auto-search unexpected failure (%s): %s", src_name, outcome)
                continue
            if not outcome:
                continue

            for item in outcome:
                calculate_score(metadata, item)
            outcome.sort(key=lambda r: r.match_score, reverse=True)
            best = outcome[0]
            if best.match_score >= self.settings.auto_match_threshold:
                qualified.append((best, priority_rank[src_name]))

        if not qualified:
            return LyricResult(ok=False, message="no_match")

        # Rank by match score (rounded to 0.01 band), word-by-word support, then source priority
        qualified.sort(
            key=lambda pair: (
                round(pair[0].match_score, 2),
                1 if pair[0].has_word_by_word else 0,
                -pair[1],
            ),
            reverse=True,
        )

        last_match: Optional[MatchInfo] = None
        for candidate, _ in qualified:
            provider = self._providers[candidate.source]
            match_info = MatchInfo.from_search_result(candidate)
            last_match = match_info

            try:
                lyrics_data, is_inst = await provider.fetch_lyrics(candidate)
            except ProviderUpstreamError as e:
                logger.warning("Lyric fetch upstream error on candidate %s: %s", candidate.source, e)
                continue

            if is_inst:
                self.cache.set(cache_key, (match_info, None, True))
                return LyricResult(ok=True, message="instrumental", match=match_info, instrumental=True)

            if lyrics_data and lyrics_data.main:
                self.cache.set(cache_key, (match_info, lyrics_data, False))
                return LyricResult(ok=True, message="matched", match=match_info, lyrics=lyrics_data)

        return LyricResult(ok=True, message="no_lyrics", match=last_match)
