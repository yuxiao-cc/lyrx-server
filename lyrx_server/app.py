"""
Thin Local FastAPI Application (L3).
Delegates all search, matching, caching, and decoding to LyrxClient.
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from lyrx import LyrxClient, LyrxSettings, UnknownProviderError

from .schemas import LyricsRequest, LyricsResponse, SearchRequest, SearchResponse

logger = logging.getLogger(__name__)


def _find_test_ui_path() -> Path:
    return Path(__file__).resolve().parent.parent / "test_ui.html"


def create_app(
    settings: Optional[LyrxSettings] = None,
    *,
    client: Optional[LyrxClient] = None,
) -> FastAPI:
    """Create a FastAPI app wrapping LyrxClient with clean lifespan management."""
    resolved_settings = settings or LyrxSettings.from_env()

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI):
        owns_client = client is None
        lyrx_client = client or LyrxClient(resolved_settings)
        fastapi_app.state.lyrx = lyrx_client
        logger.info("LyrX local server started (cache_db=%s)", resolved_settings.cache_db_path)
        try:
            yield
        finally:
            if owns_client:
                await lyrx_client.close()
            logger.info("LyrX local server stopped")

    fastapi_app = FastAPI(
        title="LyrX Lyrics API",
        description="Local-first multi-platform lyrics aggregation service",
        version="2.0.0",
        lifespan=lifespan,
    )

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @fastapi_app.get("/", response_class=HTMLResponse)
    async def root():
        html_path = _find_test_ui_path()
        if html_path.exists():
            return html_path.read_text(encoding="utf-8")
        return HTMLResponse("<h1>LyrX Server</h1><p>API is running. Visit /health.</p>")

    @fastapi_app.get("/health")
    async def health_check():
        return {"status": "ok", "service": "lyrx-server"}

    @fastapi_app.get("/api/v1/sources")
    async def list_sources():
        lyrx_client: LyrxClient = fastapi_app.state.lyrx
        return {"sources": lyrx_client.list_sources()}

    @fastapi_app.post("/api/v1/lyrics", response_model=LyricsResponse)
    async def get_lyrics(request: LyricsRequest):
        lyrx_client: LyrxClient = fastapi_app.state.lyrx

        # Direct candidate fetch when source + source_id are supplied
        if request.source and request.source_id:
            try:
                res = await lyrx_client.get_lyrics_by_id(
                    source=request.source,
                    source_id=request.source_id,
                    title=request.title,
                    artist=request.artist,
                    album=request.album,
                    duration_ms=request.duration_ms,
                    force_refresh=request.force_refresh,
                    mode=request.mode,
                    include_translation=request.include_translation,
                    include_romaji=request.include_romaji,
                )
            except UnknownProviderError as e:
                raise HTTPException(status_code=400, detail=str(e)) from e
            return LyricsResponse(**res.model_dump())

        if not request.title or not request.title.strip():
            raise HTTPException(status_code=400, detail="Title is required")

        res = await lyrx_client.get_lyrics(
            title=request.title,
            artist=request.artist,
            album=request.album,
            duration_ms=request.duration_ms,
            force_refresh=request.force_refresh,
            prefer_sources=request.prefer_sources,
            mode=request.mode,
            include_translation=request.include_translation,
            include_romaji=request.include_romaji,
        )
        return LyricsResponse(**res.model_dump())

    @fastapi_app.post("/api/v1/search", response_model=SearchResponse)
    async def search_lyrics(request: SearchRequest):
        if not request.keyword or not request.keyword.strip():
            raise HTTPException(status_code=400, detail="Keyword is required")

        lyrx_client: LyrxClient = fastapi_app.state.lyrx
        results, total_ms, prov_ms = await lyrx_client.search_detailed(
            keyword=request.keyword,
            sources=request.sources,
        )
        return SearchResponse(
            ok=True,
            results=results,
            latency_ms=total_ms,
            provider_latencies_ms=prov_ms,
        )

    return fastapi_app


app = create_app()
