"""
search_engine.py
================
Provides keyword-based search over the inverted index.

Supports:
  - Single keyword lookup
  - Multi-keyword (AND) lookup → intersection of result sets
  - Frequency-based ranking
  - Result limiting (MAX_SEARCH_RESULTS from config)
"""

from indexer.indexer import Indexer
from search.ranking_engine import RankingEngine
from utils.config import MAX_SEARCH_RESULTS
from utils.helpers import tokenise


class SearchEngine:
    """
    Keyword search engine backed by a shared Indexer instance.

    All lookups are read-only operations on the Indexer's thread-safe data,
    so no additional locking is needed here.

    Parameters
    ----------
    indexer : Indexer
        The shared, populated inverted index.
    """

    def __init__(self, indexer: Indexer) -> None:
        self._indexer = indexer
        self._ranking_engine = RankingEngine(indexer)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(self, query: str, limit: int = MAX_SEARCH_RESULTS) -> list:
        """
        Search the index for *query* and return ranked results.

        For multi-word queries, only URLs containing ALL keywords are returned
        (AND semantics).  Results are ranked by combined keyword frequency.

        Parameters
        ----------
        query : str
            One or more space-separated search keywords.
        limit : int, optional
            Maximum number of results to return (default from config).

        Returns
        -------
        list[dict]
            Each dict has:
              'url'   : str  – matching URL
              'score' : int  – combined keyword frequency (higher = more relevant)

        Returns empty list if no results found or query is empty.
        """
        if not query or not query.strip():
            return []

        # Tokenise and normalise the query
        tokens = tokenise(query)
        if not tokens:
            return []

        # Retrieve results for all tokens
        token_results: list[dict] = []
        for token in tokens:
            raw = self._indexer.search(token)  # [(url, freq), …]
            token_results.append({url: freq for url, freq in raw})

        if not token_results:
            return []

        # AND semantics: intersect all URL sets
        common_urls = set(token_results[0].keys())
        for tr in token_results[1:]:
            common_urls &= set(tr.keys())

        if not common_urls:
            return []

        # Feature 5: Dynamic Ranking of Links Based on Relevance
        url_scores = {url: 0.0 for url in common_urls}
        for token in tokens:
            ranked = self._ranking_engine.rank_results(token, common_urls)
            for url, score in ranked:
                url_scores[url] += score

        # Compute combined score for each common URL
        scored = []
        for url, score in url_scores.items():
            scored.append({"url": url, "score": round(score, 2)})

        # Sort by score descending, then URL alphabetically for stable output
        scored.sort(key=lambda x: (-x["score"], x["url"]))

        return scored[:limit]

    def format_results(self, results: list) -> str:
        """
        Convert *results* list to a human-readable string for the GUI log.

        Parameters
        ----------
        results : list[dict]
            Output of search().

        Returns
        -------
        str
            Formatted multi-line result block.
        """
        if not results:
            return "No results found."

        lines = [f"Found {len(results)} result(s):\n"]
        for i, item in enumerate(results, start=1):
            lines.append(f"  {i:>3}. [score={item['score']}]  {item['url']}")
        return "\n".join(lines)
