"""
LyrxClient (L2 Pure Library Facade).

Provides framework-free async access to:
- Concurrent multi-provider search waiting for all user-selected sources (no race cutoff)
- Actual track-completeness selection (prevents line-only results from preempting word-by-word)
- View projection switches: mode ("word" | "line"), include_translation, include_romaji
- Direct stateless lyrics fetch by (source, source_id)
- Two-tier local cache (Memory TTLCache + SQLite) with Singleflight deduplication
- End-to-end and per-provider latency telemetry (latency_ms, provider_latencies_ms)
"""

import asyncio
import logging
import time
from typing import Dict, List, Optional, Sequence, Tuple

import httpx

from .cache import CacheBackend, TieredLocalCache, make_id_cache_key, make_track_cache_key
from .core.matcher import calculate_score
from .core.models import (
    LyricMode,
    LyricResult,
    LyricsData,
    MatchInfo,
    SearchResult,
    TrackMetadata,
)
from .core.normalizer import project_lyrics_view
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

    async def _timed_search_keyword(
        self,
        source_name: str,
        keyword: str,
    ) -> Tuple[str, float, object]:
        t0 = time.perf_counter()
        try:
            res = await self._providers[source_name].search_keyword(keyword)
            return source_name, round((time.perf_counter() - t0) * 1000, 1), res
        except Exception as exc:
            return source_name, round((time.perf_counter() - t0) * 1000, 1), exc

    async def _timed_search_metadata(
        self,
        source_name: str,
        metadata: TrackMetadata,
    ) -> Tuple[str, float, object]:
        t0 = time.perf_counter()
        try:
            res = await self._providers[source_name].search(metadata)
            return source_name, round((time.perf_counter() - t0) * 1000, 1), res
        except Exception as exc:
            return source_name, round((time.perf_counter() - t0) * 1000, 1), exc

    async def search_detailed(
        self,
        keyword: str,
        sources: Optional[Sequence[str]] = None,
    ) -> Tuple[List[SearchResult], float, Dict[str, float]]:
        """Concurrently search all specified providers and return (results, latency_ms, provider_latencies_ms)."""
        t0 = time.perf_counter()
        if not keyword or not keyword.strip():
            return [], 0.0, {}

        target_sources = self._resolve_sources(sources)
        if not target_sources:
            return [], 0.0, {}

        tasks = [self._timed_search_keyword(name, keyword.strip()) for name in target_sources]
        outcomes = await asyncio.gather(*tasks)

        all_results: List[SearchResult] = []
        provider_latencies: Dict[str, float] = {}

        for src_name, elapsed_ms, outcome in outcomes:
            provider_latencies[src_name] = elapsed_ms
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
        total_ms = round((time.perf_counter() - t0) * 1000, 1)
        return all_results, total_ms, provider_latencies

    async def search(
        self,
        keyword: str,
        sources: Optional[Sequence[str]] = None,
    ) -> List[SearchResult]:
        """Concurrently search all specified providers and return results sorted by score."""
        results, _, _ = await self.search_detailed(keyword=keyword, sources=sources)
        return results

    def _finalize_view(
        self,
        raw_result: LyricResult,
        *,
        t_start: float,
        mode: LyricMode,
        include_translation: bool,
        include_romaji: bool,
        override_message: Optional[str] = None,
        override_provider_latencies: Optional[Dict[str, float]] = None,
    ) -> LyricResult:
        projected = project_lyrics_view(
            raw_result.lyrics,
            mode=mode,
            include_translation=include_translation,
            include_romaji=include_romaji,
        )
        return LyricResult(
            ok=raw_result.ok,
            message=override_message or raw_result.message,
            match=raw_result.match,
            lyrics=projected,
            instrumental=raw_result.instrumental,
            latency_ms=round((time.perf_counter() - t_start) * 1000, 2),
            provider_latencies_ms=(
                override_provider_latencies
                if override_provider_latencies is not None
                else dict(raw_result.provider_latencies_ms)
            ),
        )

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
        mode: LyricMode = "word",
        include_translation: bool = True,
        include_romaji: bool = True,
    ) -> LyricResult:
        """Directly fetch lyrics from a specific provider by its canonical source_id."""
        t0 = time.perf_counter()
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
                    return LyricResult(
                        ok=True,
                        message="instrumental",
                        match=match_info,
                        instrumental=True,
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )
                if lyrics_data is not None:
                    raw_hit = LyricResult(ok=True, message="cached", match=match_info, lyrics=lyrics_data)
                    return self._finalize_view(
                        raw_hit,
                        t_start=t0,
                        mode=mode,
                        include_translation=include_translation,
                        include_romaji=include_romaji,
                        override_provider_latencies={},
                    )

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

        tf = time.perf_counter()
        try:
            lyrics_data, is_inst = await provider.fetch_lyrics_by_id(
                source_id.strip(),
                title=title,
                duration_ms=duration_ms,
            )
            fetch_ms = round((time.perf_counter() - tf) * 1000, 1)
        except ProviderUpstreamError as e:
            fetch_ms = round((time.perf_counter() - tf) * 1000, 1)
            logger.warning("Direct lyric fetch upstream error: %s", e)
            return LyricResult(
                ok=False,
                message="fetch_error",
                match=match_info,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                provider_latencies_ms={source: fetch_ms},
            )

        prov_lat = {source: fetch_ms}
        if is_inst:
            self.cache.set(cache_key, (match_info, None, True))
            return LyricResult(
                ok=True,
                message="instrumental",
                match=match_info,
                instrumental=True,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                provider_latencies_ms=prov_lat,
            )

        if lyrics_data and lyrics_data.main:
            self.cache.set(cache_key, (match_info, lyrics_data, False))
            raw_res = LyricResult(
                ok=True,
                message="matched",
                match=match_info,
                lyrics=lyrics_data,
                provider_latencies_ms=prov_lat,
            )
            return self._finalize_view(
                raw_res,
                t_start=t0,
                mode=mode,
                include_translation=include_translation,
                include_romaji=include_romaji,
            )

        return LyricResult(
            ok=True,
            message="no_lyrics",
            match=match_info,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            provider_latencies_ms=prov_lat,
        )

    async def get_lyrics(
        self,
        title: str,
        artist: str = "",
        album: str = "",
        duration_ms: int = 0,
        *,
        force_refresh: bool = False,
        prefer_sources: Optional[Sequence[str]] = None,
        mode: LyricMode = "word",
        include_translation: bool = True,
        include_romaji: bool = True,
    ) -> LyricResult:
        """
        Fetch best-matching lyrics across user-selected providers using full concurrent
        search, actual track-completeness ranking, two-tier caching, and Singleflight dedup.
        """
        t0 = time.perf_counter()
        if not title or not title.strip():
            return LyricResult(ok=False, message="invalid_request")

        target_sources = self._resolve_sources(prefer_sources)
        if not target_sources:
            return LyricResult(ok=False, message="no_match")

        word_key = make_track_cache_key(title, artist, duration_ms, target_sources, mode="word")
        line_key = make_track_cache_key(title, artist, duration_ms, target_sources, mode="line")
        primary_key = word_key if mode == "word" else line_key

        if not force_refresh:
            # Always check full word-by-word cache first (satisfies both word and line modes)
            cached = self.cache.get(word_key)
            if cached is None and mode == "line":
                cached = self.cache.get(line_key)
            if cached is not None:
                match_info, lyrics_data, is_inst = cached
                if is_inst:
                    return LyricResult(
                        ok=True,
                        message="instrumental",
                        match=match_info,
                        instrumental=True,
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )
                if lyrics_data is not None:
                    raw_hit = LyricResult(ok=True, message="cached", match=match_info, lyrics=lyrics_data)
                    return self._finalize_view(
                        raw_hit,
                        t_start=t0,
                        mode=mode,
                        include_translation=include_translation,
                        include_romaji=include_romaji,
                        override_provider_latencies={},
                    )

        # Singleflight deduplication across identical concurrent requests
        if not force_refresh:
            existing_flight = self._inflight.get(word_key) or (
                self._inflight.get(line_key) if mode == "line" else None
            )
            if existing_flight is not None:
                shared_raw = await asyncio.shield(existing_flight)
                return self._finalize_view(
                    shared_raw,
                    t_start=t0,
                    mode=mode,
                    include_translation=include_translation,
                    include_romaji=include_romaji,
                )

        loop = asyncio.get_running_loop()
        future: asyncio.Future[LyricResult] = loop.create_future()
        if not force_refresh:
            self._inflight[primary_key] = future

        try:
            raw_result = await self._fetch_best_lyrics(
                metadata=TrackMetadata(
                    title=title.strip(),
                    artist=artist.strip(),
                    album=album.strip(),
                    duration=duration_ms,
                ),
                target_sources=target_sources,
                word_key=word_key,
                line_key=line_key,
                mode=mode,
                include_translation=include_translation,
                include_romaji=include_romaji,
            )
            if not future.done():
                future.set_result(raw_result)
            return self._finalize_view(
                raw_result,
                t_start=t0,
                mode=mode,
                include_translation=include_translation,
                include_romaji=include_romaji,
            )
        except Exception as e:
            if not future.done():
                future.set_exception(e)
            raise
        finally:
            if not force_refresh and self._inflight.get(primary_key) is future:
                self._inflight.pop(primary_key, None)

    async def _fetch_best_lyrics(
        self,
        *,
        metadata: TrackMetadata,
        target_sources: List[str],
        word_key: str,
        line_key: str,
        mode: LyricMode,
        include_translation: bool,
        include_romaji: bool,
    ) -> LyricResult:
        # 1. Wait for all selected sources concurrently (no premature race cancellation)
        tasks = [self._timed_search_metadata(name, metadata) for name in target_sources]
        outcomes = await asyncio.gather(*tasks)

        priority_rank = {name: idx for idx, name in enumerate(target_sources)}
        provider_latencies: Dict[str, float] = {}
        qualified: List[Tuple[SearchResult, int]] = []

        for src_name, elapsed_ms, outcome in outcomes:
            provider_latencies[src_name] = elapsed_ms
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
            return LyricResult(
                ok=False,
                message="no_match",
                provider_latencies_ms=provider_latencies,
            )

        # 2. Initial candidate ordering before lyric download
        if mode == "word":
            qualified.sort(
                key=lambda pair: (
                    round(pair[0].match_score, 2),
                    1 if pair[0].has_word_by_word else 0,
                    1 if (include_translation and pair[0].has_translation) else 0,
                    -pair[1],
                ),
                reverse=True,
            )
        else:
            qualified.sort(
                key=lambda pair: (
                    round(pair[0].match_score, 2),
                    1 if (include_translation and pair[0].has_translation) else 0,
                    -pair[1],
                ),
                reverse=True,
            )

        top_score = qualified[0][0].match_score
        competitive_floor = max(self.settings.auto_match_threshold, top_score - 0.15)

        # 3. Fetch lyrics and verify actual track completeness (avoid pseudo-word-by-word preemption)
        fetched_pool: List[Tuple[MatchInfo, LyricsData, bool, bool, bool, int]] = []
        last_match: Optional[MatchInfo] = None

        for idx, (candidate, prio_rank) in enumerate(qualified):
            if fetched_pool and candidate.match_score < competitive_floor:
                break

            provider = self._providers[candidate.source]
            match_info = MatchInfo.from_search_result(candidate)
            last_match = match_info

            tf = time.perf_counter()
            try:
                lyrics_data, is_inst = await provider.fetch_lyrics(candidate)
                fetch_ms = round((time.perf_counter() - tf) * 1000, 1)
                provider_latencies[candidate.source] = round(
                    provider_latencies.get(candidate.source, 0.0) + fetch_ms, 1
                )
            except ProviderUpstreamError as e:
                fetch_ms = round((time.perf_counter() - tf) * 1000, 1)
                provider_latencies[candidate.source] = round(
                    provider_latencies.get(candidate.source, 0.0) + fetch_ms, 1
                )
                logger.warning("Lyric fetch upstream error on candidate %s: %s", candidate.source, e)
                continue

            if is_inst:
                self.cache.set(word_key, (match_info, None, True))
                return LyricResult(
                    ok=True,
                    message="instrumental",
                    match=match_info,
                    instrumental=True,
                    provider_latencies_ms=provider_latencies,
                )

            if lyrics_data and lyrics_data.main:
                is_truncated_stub = (
                    len(lyrics_data.main) <= 3 and len(lyrics_data.translation) >= 10
                )
                has_words = (not is_truncated_stub) and any(
                    bool(ln.syllables) for ln in lyrics_data.main
                )
                has_trans = bool(lyrics_data.translation)
                has_roma = bool(lyrics_data.romaji)
                fetched_pool.append(
                    (
                        match_info,
                        lyrics_data,
                        has_words,
                        has_trans,
                        has_roma,
                        prio_rank,
                        is_truncated_stub,
                    )
                )

                remaining_comp = [
                    c for c, _ in qualified[idx + 1 :] if c.match_score >= competitive_floor
                ]
                missing_words = (
                    mode == "word"
                    and not has_words
                    and any(c.has_word_by_word for c in remaining_comp)
                )
                missing_trans = (
                    include_translation
                    and not has_trans
                    and any(c.has_translation for c in remaining_comp)
                )
                if not is_truncated_stub and not missing_words and not missing_trans:
                    break

        if fetched_pool:
            fetched_pool.sort(
                key=lambda item: (
                    0 if item[6] else 1,
                    1 if (mode == "word" and item[2]) else 0,
                    (1 if (include_translation and item[3]) else 0)
                    + (1 if (include_romaji and item[4]) else 0),
                    round(item[0].match_score, 2),
                    -item[5],
                ),
                reverse=True,
            )
            best_match, best_lyrics, best_has_words, _, _, _, _ = fetched_pool[0]
            target_cache_key = word_key if (best_has_words or mode == "word") else line_key
            self.cache.set(target_cache_key, (best_match, best_lyrics, False))
            return LyricResult(
                ok=True,
                message="matched",
                match=best_match,
                lyrics=best_lyrics,
                provider_latencies_ms=provider_latencies,
            )

        return LyricResult(
            ok=True,
            message="no_lyrics",
            match=last_match,
            provider_latencies_ms=provider_latencies,
        )
