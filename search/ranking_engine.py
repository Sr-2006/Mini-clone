"""
ranking_engine.py
=================
Implements dynamic multi-signal ranking for search results.
"""

from utils.config import RANKING_WEIGHTS
import math

class RankingEngine:
    """
    Ranks URLs matching a search query by combining multiple signals:
    - Base TF-IDF score
    - Key reference boost (if the query is a key reference for the page)
    - Semantic similarity (if the query implies a category)
    - Freshness (heuristic based on depth or dummy value for now)
    """
    
    def __init__(self, indexer):
        self._indexer = indexer
        self._weights = RANKING_WEIGHTS
        
    def rank_results(self, keyword: str, matching_urls: set) -> list:
        """
        Takes a keyword and a set of URLs that contain it,
        returns a sorted list of (url, total_score).
        """
        results = []
        keyword = keyword.lower().strip()
        
        with self._indexer._lock:
            # For TF-IDF
            N = max(2, self._indexer.total_urls)
            df = len(matching_urls) + 1
            idf = math.log10(N / df)
            
            for url in matching_urls:
                # 1. Base TF-IDF Score
                # frequency of keyword in this url
                tf = self._indexer._url_keyword_freq.get(url, {}).get(keyword, 1)
                tf_idf_score = tf * idf
                
                # 2. Key Reference Boost
                key_ref_boost = 0.0
                if url in self._indexer._key_references_index.get(keyword, set()):
                    key_ref_boost = 5.0  # arbitrary high boost
                    
                # 3. Semantic Similarity (Dummy heuristic: if keyword is in topic)
                semantic_score = 0.0
                meta = self._indexer._semantic_meta.get(url, {})
                topic = meta.get("topic", "general")
                if topic != "general" and keyword in topic:
                    semantic_score = 2.0
                    
                # 4. Freshness
                # We don't have crawl timestamps right now, so we can use a dummy 0.0
                freshness_score = 0.0
                
                # Weighted Sum
                total_score = (
                    (tf_idf_score * self._weights.get("tf_idf", 1.0)) +
                    (key_ref_boost * self._weights.get("key_reference", 2.0)) +
                    (semantic_score * self._weights.get("semantic", 1.5)) +
                    (freshness_score * self._weights.get("freshness", 0.5))
                )
                
                results.append((url, total_score))
                
        # Sort descending by total score
        results.sort(key=lambda x: x[1], reverse=True)
        return results
