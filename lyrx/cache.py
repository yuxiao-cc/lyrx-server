"""
L2 Two-Tier Local Cache (Memory TTLCache + stdlib SQLite Disk Persistence).

Zero external services required:
- L1: bounded cachetools.TTLCache for sub-millisecond hot hits
- L2: stdlib sqlite3 (WAL mode) so cached lyrics survive restarts and work offline
"""

import hashlib
import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Optional, Protocol, Sequence, Tuple

from cachetools import TTLCache

from .core.models import LyricsData, MatchInfo

logger = logging.getLogger(__name__)

CacheValue = Tuple[MatchInfo, Optional[LyricsData], bool]


def make_track_cache_key(
    title: str,
    artist: str,
    duration_ms: int,
    prefer_sources: Sequence[str],
    mode: str = "word",
) -> str:
    """Build deterministic cache key scoped to track metadata, source priority, and mode."""
    norm_title = (title or "").strip().lower()
    norm_artist = (artist or "").strip().lower()
    sources_sig = ",".join(prefer_sources)
    mode_suffix = "" if mode == "word" else f"|{mode}"
    raw = f"track|{norm_title}|{norm_artist}|{duration_ms // 1000}|{sources_sig}{mode_suffix}"
    return "lyrx:t:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def make_id_cache_key(source: str, source_id: str) -> str:
    """Build deterministic cache key for direct (source, source_id) lookups."""
    raw = f"id|{source}|{source_id}"
    return "lyrx:id:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _serialize(entry: CacheValue) -> str:
    match, lyrics, is_instrumental = entry
    return json.dumps(
        {
            "match": match.model_dump(),
            "lyrics": lyrics.model_dump() if lyrics else None,
            "instrumental": is_instrumental,
        },
        ensure_ascii=False,
    )


def _deserialize(raw: str) -> Optional[CacheValue]:
    try:
        data = json.loads(raw)
        match = MatchInfo(**data["match"])
        lyrics = LyricsData(**data["lyrics"]) if data.get("lyrics") else None
        return match, lyrics, bool(data.get("instrumental", False))
    except Exception as e:
        logger.warning("Failed to deserialize cached entry: %s", e)
        return None


class CacheBackend(Protocol):
    """Minimal cache backend contract."""

    def get(self, key: str) -> Optional[CacheValue]: ...

    def set(self, key: str, value: CacheValue, ttl: Optional[int] = None) -> None: ...

    def clear(self) -> None: ...

    def size(self) -> int: ...

    def close(self) -> None: ...


class MemoryTTLCache:
    """Bounded in-memory TTL cache powered by cachetools.TTLCache."""

    def __init__(self, max_size: int = 2000, ttl: int = 86400 * 7):
        self._cache: TTLCache[str, CacheValue] = TTLCache(maxsize=max_size, ttl=ttl)

    def get(self, key: str) -> Optional[CacheValue]:
        return self._cache.get(key)

    def set(self, key: str, value: CacheValue, ttl: Optional[int] = None) -> None:
        self._cache[key] = value

    def clear(self) -> None:
        self._cache.clear()

    def size(self) -> int:
        return len(self._cache)

    def close(self) -> None:
        pass


class SQLiteCache:
    """Zero-dependency persistent local cache backed by stdlib sqlite3 (WAL mode)."""

    def __init__(self, db_path: str, default_ttl: int = 86400 * 7):
        self._db_path = Path(db_path)
        self._default_ttl = default_ttl
        if self._db_path.parent and str(self._db_path.parent) not in ("", "."):
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS lyrics_cache (
                cache_key TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                expires_at REAL NOT NULL
            )
            """
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_lyrics_cache_exp ON lyrics_cache(expires_at)"
        )
        self._conn.commit()

    def get(self, key: str) -> Optional[CacheValue]:
        now = time.time()
        row = self._conn.execute(
            "SELECT payload, expires_at FROM lyrics_cache WHERE cache_key = ?",
            (key,),
        ).fetchone()
        if row is None:
            return None
        payload, expires_at = row
        if expires_at <= now:
            self._conn.execute("DELETE FROM lyrics_cache WHERE cache_key = ?", (key,))
            self._conn.commit()
            return None
        return _deserialize(payload)

    def set(self, key: str, value: CacheValue, ttl: Optional[int] = None) -> None:
        effective_ttl = self._default_ttl if ttl is None else ttl
        expires_at = time.time() + effective_ttl
        payload = _serialize(value)
        self._conn.execute(
            """
            INSERT INTO lyrics_cache (cache_key, payload, expires_at)
            VALUES (?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                payload = excluded.payload,
                expires_at = excluded.expires_at
            """,
            (key, payload, expires_at),
        )
        self._conn.commit()

    def clear(self) -> None:
        self._conn.execute("DELETE FROM lyrics_cache")
        self._conn.commit()

    def size(self) -> int:
        now = time.time()
        row = self._conn.execute(
            "SELECT COUNT(*) FROM lyrics_cache WHERE expires_at > ?",
            (now,),
        ).fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        self._conn.close()


class TieredLocalCache:
    """Two-tier local cache: fast MemoryTTLCache (L1) backed by optional SQLiteCache (L2)."""

    def __init__(
        self,
        max_size: int = 2000,
        ttl: int = 86400 * 7,
        db_path: Optional[str] = ".lyrx_cache.db",
    ):
        self.l1 = MemoryTTLCache(max_size=max_size, ttl=ttl)
        self.l2: Optional[SQLiteCache] = SQLiteCache(db_path, default_ttl=ttl) if db_path else None

    def get(self, key: str) -> Optional[CacheValue]:
        hit = self.l1.get(key)
        if hit is not None:
            return hit
        if self.l2 is not None:
            disk_hit = self.l2.get(key)
            if disk_hit is not None:
                self.l1.set(key, disk_hit)
                return disk_hit
        return None

    def set(self, key: str, value: CacheValue, ttl: Optional[int] = None) -> None:
        self.l1.set(key, value, ttl=ttl)
        if self.l2 is not None:
            self.l2.set(key, value, ttl=ttl)

    def clear(self) -> None:
        self.l1.clear()
        if self.l2 is not None:
            self.l2.clear()

    def size(self) -> int:
        return self.l2.size() if self.l2 is not None else self.l1.size()

    def close(self) -> None:
        self.l1.close()
        if self.l2 is not None:
            self.l2.close()
