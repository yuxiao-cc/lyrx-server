"""
LyrX Runtime Settings (L2).
Centralizes local daemon and library configuration; replaces unused legacy config.py.
"""

import os
from dataclasses import dataclass
from typing import Optional, Tuple

from .providers import DEFAULT_PROVIDER_ORDER


@dataclass(frozen=True)
class LyrxSettings:
    """Configuration for LyrxClient and the optional local HTTP server."""

    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False

    request_timeout: float = 10.0
    auto_match_threshold: float = 0.60
    default_source_priority: Tuple[str, ...] = DEFAULT_PROVIDER_ORDER

    cache_ttl: int = 86400 * 7  # 7 days for local persistent cache
    cache_max_size: int = 2000
    cache_db_path: Optional[str] = ".lyrx_cache.db"

    user_agent: str = "LyrX/2.0 (Python)"

    @classmethod
    def from_env(cls) -> "LyrxSettings":
        """Build settings with optional LYRX_* environment variable overrides."""
        defaults = cls()
        raw_sources = os.environ.get("LYRX_DEFAULT_SOURCES", "").strip()
        sources = (
            tuple(s.strip() for s in raw_sources.split(",") if s.strip())
            if raw_sources
            else defaults.default_source_priority
        )
        raw_db = os.environ.get("LYRX_CACHE_DB_PATH")
        if raw_db is None:
            db_path = defaults.cache_db_path
        else:
            db_path = raw_db.strip() or None

        return cls(
            host=os.environ.get("LYRX_HOST", defaults.host),
            port=int(os.environ.get("LYRX_PORT", str(defaults.port))),
            debug=os.environ.get("LYRX_DEBUG", "false").lower() in ("1", "true", "yes"),
            request_timeout=float(os.environ.get("LYRX_TIMEOUT", str(defaults.request_timeout))),
            auto_match_threshold=float(
                os.environ.get("LYRX_MATCH_THRESHOLD", str(defaults.auto_match_threshold))
            ),
            default_source_priority=sources,
            cache_ttl=int(os.environ.get("LYRX_CACHE_TTL", str(defaults.cache_ttl))),
            cache_max_size=int(os.environ.get("LYRX_CACHE_MAX_SIZE", str(defaults.cache_max_size))),
            cache_db_path=db_path,
            user_agent=os.environ.get("LYRX_USER_AGENT", defaults.user_agent),
        )
