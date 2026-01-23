"""
Cache Manager
Supports both in-memory cache (local) and Redis cache (Vercel/production).
"""

import os
import json
import logging
import hashlib
from typing import Optional, Tuple

from .models import LyricsData, SearchResult, LyricLine, LyricSyllable


logger = logging.getLogger(__name__)


# Check if Redis URL is configured
REDIS_URL = os.environ.get("REDIS_URL")


class CacheManager:
    """Cache for lyrics data. Uses Redis if available, otherwise in-memory."""
    
    def __init__(self, max_size: int = 1000, ttl: int = 86400):
        self.ttl = ttl
        self._redis = None
        self._memory_cache = {}
        
        if REDIS_URL:
            try:
                import redis
                self._redis = redis.from_url(REDIS_URL, decode_responses=True)
                self._redis.ping()
                logger.info("Redis cache initialized successfully")
            except Exception as e:
                logger.warning(f"Redis connection failed, falling back to memory cache: {e}")
                self._redis = None
        else:
            logger.info("No REDIS_URL configured, using in-memory cache")
    
    def _normalize(self, text: str) -> str:
        if not text:
            return ""
        return text.lower().strip()
    
    def _make_key(self, title: str, artist: str, duration: int) -> str:
        normalized = f"{self._normalize(title)}_{self._normalize(artist)}_{duration // 1000}"
        return "lyrx:" + hashlib.md5(normalized.encode('utf-8')).hexdigest()
    
    def _serialize_result(self, match: SearchResult, lyrics_data: Optional[LyricsData], is_instrumental: bool) -> str:
        """Serialize cache data to JSON string."""
        data = {
            "match": match.model_dump() if match else None,
            "lyrics": lyrics_data.model_dump() if lyrics_data else None,
            "instrumental": is_instrumental
        }
        return json.dumps(data, ensure_ascii=False)
    
    def _deserialize_result(self, data_str: str) -> Optional[Tuple[SearchResult, Optional[LyricsData], bool]]:
        """Deserialize JSON string to cache data."""
        try:
            data = json.loads(data_str)
            match = SearchResult(**data["match"]) if data.get("match") else None
            lyrics = None
            if data.get("lyrics"):
                lyrics = LyricsData(**data["lyrics"])
            return (match, lyrics, data.get("instrumental", False))
        except Exception as e:
            logger.error(f"Failed to deserialize cache data: {e}")
            return None
    
    def get(self, title: str, artist: str, duration: int) -> Optional[Tuple[SearchResult, LyricsData, bool]]:
        key = self._make_key(title, artist, duration)
        
        if self._redis:
            try:
                data = self._redis.get(key)
                if data:
                    logger.debug(f"Redis cache hit for key: {key}")
                    return self._deserialize_result(data)
            except Exception as e:
                logger.error(f"Redis get error: {e}")
        else:
            if key in self._memory_cache:
                logger.debug(f"Memory cache hit for key: {key}")
                return self._memory_cache[key]
        
        logger.debug(f"Cache miss for key: {key}")
        return None
    
    def set(
        self, 
        title: str, 
        artist: str, 
        duration: int,
        match: SearchResult,
        lyrics_data: Optional[LyricsData],
        is_instrumental: bool
    ) -> None:
        key = self._make_key(title, artist, duration)
        
        if self._redis:
            try:
                data = self._serialize_result(match, lyrics_data, is_instrumental)
                self._redis.setex(key, self.ttl, data)
                logger.debug(f"Cached to Redis: {key}")
            except Exception as e:
                logger.error(f"Redis set error: {e}")
        else:
            self._memory_cache[key] = (match, lyrics_data, is_instrumental)
            logger.debug(f"Cached to memory: {key}")
    
    def clear(self) -> None:
        if self._redis:
            try:
                keys = self._redis.keys("lyrx:*")
                if keys:
                    self._redis.delete(*keys)
            except Exception as e:
                logger.error(f"Redis clear error: {e}")
        else:
            self._memory_cache.clear()
        logger.info("Cache cleared")
    
    def size(self) -> int:
        if self._redis:
            try:
                return len(self._redis.keys("lyrx:*"))
            except:
                return 0
        return len(self._memory_cache)


# Global cache instance
_cache_instance: Optional[CacheManager] = None


def get_cache() -> CacheManager:
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = CacheManager()
    return _cache_instance
