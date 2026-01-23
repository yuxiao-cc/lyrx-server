"""
LyrX Server API Routes
FastAPI application with lyrics endpoints.
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import List
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from .models import (
    LyricsRequest, LyricsResponse, 
    SearchRequest, SearchResponse,
    ErrorResponse, LyricsData
)
from .lyric_service import get_lyric_service
from .search_service import get_search_service


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    logger.info("LyrX Server starting...")
    yield
    logger.info("LyrX Server shutting down...")
    # Close providers
    search_service = get_search_service()
    await search_service.close()


# Create FastAPI app
app = FastAPI(
    title="LyrX Lyrics API",
    description="Multi-platform lyrics aggregation service",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the test UI as homepage."""
    # Get the path to test_ui.html relative to this file
    base_dir = Path(__file__).parent.parent
    html_path = base_dir / "test_ui.html"
    
    if html_path.exists():
        return html_path.read_text(encoding="utf-8")
    else:
        return HTMLResponse(
            content="<h1>LyrX Server</h1><p>API is running. Visit /health to check status.</p>",
            status_code=200
        )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "lyrx-server"}


@app.post("/api/v1/lyrics", response_model=LyricsResponse)
async def get_lyrics(request: LyricsRequest):
    """
    Get lyrics for a track.
    
    This is the main API endpoint. It searches for the best matching song
    across multiple platforms (QQ Music, Netease, Kugou, Lrclib) and returns
    the lyrics with word-by-word timing when available.
    
    Request body:
    - title: Song title (required)
    - artist: Artist name (optional)
    - album: Album name (optional)
    - duration_ms: Song duration in milliseconds (optional, improves matching)
    - force_refresh: Bypass cache and fetch fresh lyrics (optional, default: false)
    - prefer_sources: List of preferred sources in priority order (optional)
    
    Response:
    - ok: Whether the request succeeded
    - message: Status message (matched, no_match, instrumental, etc.)
    - match: Information about the matched song
    - lyrics: Lyrics data with main, translation, and romaji tracks
    - instrumental: Whether the track is instrumental
    """
    lyric_service = get_lyric_service()
    
    try:
        match_info, lyrics_data, is_instrumental, message = await lyric_service.get_lyrics(
            title=request.title,
            artist=request.artist,
            album=request.album,
            duration_ms=request.duration_ms,
            force_refresh=request.force_refresh,
            prefer_sources=request.prefer_sources
        )
        
        if message == "invalid_request":
            raise HTTPException(status_code=400, detail="Title is required")
        
        if message == "no_match":
            return LyricsResponse(
                ok=False,
                message="no_match",
                match=None,
                lyrics=None,
                instrumental=False
            )
        
        if is_instrumental:
            return LyricsResponse(
                ok=True,
                message="instrumental",
                match=match_info,
                lyrics=None,
                instrumental=True
            )
        
        if message == "no_lyrics":
            return LyricsResponse(
                ok=True,
                message="no_lyrics",
                match=match_info,
                lyrics=None,
                instrumental=False
            )
        
        return LyricsResponse(
            ok=True,
            message=message,
            match=match_info,
            lyrics=lyrics_data,
            instrumental=False
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing lyrics request: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/search", response_model=SearchResponse)
async def search_lyrics(request: SearchRequest):
    """
    Search for songs by keyword.
    
    This endpoint searches all specified sources for songs matching the keyword
    and returns a list of candidates. This is useful for manual song selection.
    
    Request body:
    - keyword: Search keyword (required)
    - sources: List of sources to search (optional, default: all sources)
    
    Response:
    - ok: Whether the request succeeded
    - results: List of search results sorted by match score
    """
    if not request.keyword:
        raise HTTPException(status_code=400, detail="Keyword is required")
    
    search_service = get_search_service()
    
    try:
        results = await search_service.manual_search(
            keyword=request.keyword,
            sources=request.sources
        )
        
        return SearchResponse(
            ok=True,
            results=results
        )
        
    except Exception as e:
        logger.error(f"Error processing search request: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/sources")
async def list_sources():
    """List available lyric sources."""
    return {
        "sources": [
            {"name": "QQMusic", "description": "QQ Music - Chinese music platform"},
            {"name": "Netease", "description": "Netease Cloud Music - Chinese music platform"},
            {"name": "Kugou", "description": "Kugou Music - Chinese music platform"},
            {"name": "Lrclib", "description": "Lrclib.net - Open lyrics database"}
        ]
    }
