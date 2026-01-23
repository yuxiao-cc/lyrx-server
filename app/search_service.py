"""
Search Service
Multi-platform search aggregation with priority-based source selection.
"""

import logging
from typing import List, Optional, Dict, Type

from .models import TrackMetadata, SearchResult
from .match_helper import calculate_score
from .providers.base_provider import BaseProvider
from .providers.qq_provider import QQMusicProvider
from .providers.netease_provider import NeteaseProvider
from .providers.kugou_provider import KugouProvider
from .providers.lrclib_provider import LrclibProvider


logger = logging.getLogger(__name__)


# Default match threshold
AUTO_MATCH_THRESHOLD = 0.60


class SearchService:
    """Multi-platform search service with priority-based selection."""
    
    def __init__(self):
        self._providers: Dict[str, BaseProvider] = {}
        self._initialize_providers()
    
    def _initialize_providers(self):
        """Initialize all providers."""
        self._providers = {
            "QQMusic": QQMusicProvider(),
            "Netease": NeteaseProvider(),
            "Kugou": KugouProvider(),
            "Lrclib": LrclibProvider()
        }
        logger.info(f"Initialized {len(self._providers)} search providers")
    
    async def close(self):
        """Close all providers."""
        for provider in self._providers.values():
            await provider.close()
    
    def get_provider(self, source_name: str) -> Optional[BaseProvider]:
        """Get provider by source name."""
        return self._providers.get(source_name)
    
    async def auto_search(
        self, 
        metadata: TrackMetadata, 
        priority: List[str],
        threshold: float = AUTO_MATCH_THRESHOLD
    ) -> Optional[SearchResult]:
        """
        Search for the best matching song across platforms.
        
        Searches platforms in priority order, returning the first result
        that exceeds the match threshold.
        
        Args:
            metadata: Track metadata to search for
            priority: List of source names in priority order
            threshold: Minimum match score to accept
        
        Returns:
            Best matching SearchResult, or None if no match found
        """
        logger.info(f"Auto search for: '{metadata.title}' by '{metadata.artist}'")
        
        for source_name in priority:
            provider = self._providers.get(source_name)
            if not provider:
                logger.warning(f"Provider not found: {source_name}")
                continue
            
            logger.debug(f"Trying source: {source_name}")
            
            try:
                results = await provider.search(metadata)
                
                if not results:
                    logger.debug(f"No results from {source_name}")
                    continue
                
                # Calculate match scores
                for result in results:
                    calculate_score(metadata, result)
                
                # Sort by score
                results.sort(key=lambda r: r.match_score, reverse=True)
                
                best_result = results[0]
                logger.info(
                    f"Best match from {source_name}: '{best_result.title}' "
                    f"(score: {best_result.match_score:.4f})"
                )
                
                if best_result.match_score >= threshold:
                    logger.info(f"Match accepted from {source_name}")
                    return best_result
                else:
                    logger.debug(f"Score below threshold, trying next source")
                    
            except Exception as e:
                logger.error(f"Search failed for {source_name}: {e}")
                continue
        
        logger.info("No confident match found from any source")
        return None
    
    async def manual_search(
        self, 
        keyword: str, 
        sources: List[str]
    ) -> List[SearchResult]:
        """
        Search all specified sources for a keyword.
        
        Args:
            keyword: Search keyword
            sources: List of source names to search
        
        Returns:
            List of all search results from all sources, sorted by match score
        """
        logger.info(f"Manual search for keyword: '{keyword}'")
        
        all_results: List[SearchResult] = []
        
        for source_name in sources:
            provider = self._providers.get(source_name)
            if not provider:
                logger.warning(f"Provider not found: {source_name}")
                continue
            
            try:
                results = await provider.search_keyword(keyword)
                all_results.extend(results)
                logger.debug(f"Got {len(results)} results from {source_name}")
            except Exception as e:
                logger.error(f"Search failed for {source_name}: {e}")
                continue
        
        # Create dummy metadata for scoring
        dummy_metadata = TrackMetadata(title=keyword)
        
        # Calculate scores
        for result in all_results:
            calculate_score(dummy_metadata, result)
        
        # Sort by score
        all_results.sort(key=lambda r: r.match_score, reverse=True)
        
        logger.info(f"Manual search complete: {len(all_results)} total results")
        return all_results


# Global service instance
_search_service: Optional[SearchService] = None


def get_search_service() -> SearchService:
    """Get global search service instance."""
    global _search_service
    if _search_service is None:
        _search_service = SearchService()
    return _search_service
