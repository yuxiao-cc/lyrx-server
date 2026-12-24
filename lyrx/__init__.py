"""
LyrX - Local-First Multi-Platform Lyrics Aggregation Library.
"""

from .cache import CacheBackend, MemoryTTLCache, SQLiteCache, TieredLocalCache
from .client import LyrxClient
from .core.models import (
    LyricLine,
    LyricMode,
    LyricResult,
    LyricsData,
    LyricSyllable,
    MatchInfo,
    SearchResult,
    TrackMetadata,
)
from .exceptions import LyrxError, ProviderUpstreamError, UnknownProviderError
from .settings import LyrxSettings

__all__ = [
    "LyrxClient",
    "LyrxSettings",
    "CacheBackend",
    "MemoryTTLCache",
    "SQLiteCache",
    "TieredLocalCache",
    "LyrxError",
    "ProviderUpstreamError",
    "UnknownProviderError",
    "LyricMode",
    "LyricSyllable",
    "LyricLine",
    "LyricsData",
    "TrackMetadata",
    "SearchResult",
    "MatchInfo",
    "LyricResult",
]
