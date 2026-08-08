"""
indexer.py
==========
Thread-safe inverted index implementation.

Data Structure:
  inverted_index : dict[str, set[str]]
    keyword  →  set of URLs containing the keyword

  url_keyword_freq : dict[str, dict[str, int]]
    url  →  { keyword: frequency }     (used for relevance ranking)

Thread Safety:
  A threading.RLock (re-entrant lock) guards all mutations so multiple worker
  threads can safely call index_page() concurrently.

Persistence:
  save() / load() serialise the index to / from data/index.json.
"""

import threading
from collections import Counter

from utils.config import INDEX_FILE_PATH
from utils.helpers import save_json, load_json


class Indexer:
    """
    Thread-safe inverted index supporting keyword → URL lookup and ranking.

    Public API
    ----------
    index_page(page: HTMLPage) -> None
        Add a crawled page's keywords to the index.
    search(keyword: str) -> list[tuple[str, int]]
        Return [(url, frequency), …] sorted by frequency, descending.
    all_keywords() -> list[str]
        Return a sorted list of all indexed keywords.
    save() -> None
        Persist the index to disk (data/index.json).
    load() -> None
        Load a previously saved index from disk.
    clear() -> None
        Reset the index (called before a new crawl).
    """

    def __init__(self) -> None:
        # keyword → set of URLs
        self._inverted_index: dict[str, set] = {}

        # url → {keyword: frequency/weight}  (for relevance ranking)
        self._url_keyword_freq: dict[str, dict] = {}
        
        # key reference → set of URLs
        self._key_references_index: dict[str, set] = {}
        
        # url → semantic metadata dict
        self._semantic_meta: dict[str, dict] = {}

        # Re-entrant lock – safe to acquire multiple times from same thread
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # Index mutation
    # ------------------------------------------------------------------

    def index_page(self, page) -> None:
        """
        Add all keywords and key references from *page* to the inverted index.

        Thread-safe: acquires self._lock before modifying shared dicts.

        Parameters
        ----------
        page : HTMLPage
            A fully parsed page object with keywords populated.
        """
        url = page.url
        keywords_weighted = page.keywords
        key_references = page.key_references
        
        # Expecting keywords as list of tuples: [(keyword, weight), ...]
        # If it's old format (list of str), handle gracefully
        freq = {}
        if keywords_weighted:
            if isinstance(keywords_weighted[0], tuple):
                for kw, weight in keywords_weighted:
                    freq[kw] = weight
            else:
                from collections import Counter
                freq = dict(Counter(keywords_weighted))

        with self._lock:
            # Index keywords
            for keyword in freq:
                if keyword not in self._inverted_index:
                    self._inverted_index[keyword] = set()
                self._inverted_index[keyword].add(url)
            self._url_keyword_freq[url] = dict(freq)
            
            # Index key references
            for ref in key_references:
                if ref not in self._key_references_index:
                    self._key_references_index[ref] = set()
                self._key_references_index[ref].add(url)
                
            # Index semantic meta if it exists
            if hasattr(page, 'semantic_meta') and page.semantic_meta:
                self._semantic_meta[url] = page.semantic_meta

    # ------------------------------------------------------------------
    # Search / retrieval
    # ------------------------------------------------------------------

    def search(self, keyword: str) -> list:
        """
        Look up *keyword* and return URLs ranked by term frequency.

        Parameters
        ----------
        keyword : str
            The search term (will be lowercased before lookup).

        Returns
        -------
        list[tuple[str, int]]
            [(url, frequency), …] sorted by frequency descending.
            Returns empty list if keyword not found.
        """
        keyword = keyword.lower().strip()
        with self._lock:
            matching_urls = self._inverted_index.get(keyword, set()).copy()

        if not matching_urls:
            return []

        # Build (url, freq) pairs and sort by frequency descending
        results = []
        for url in matching_urls:
            freq = self._url_keyword_freq.get(url, {}).get(keyword, 1)
            results.append((url, freq))

        results.sort(key=lambda x: x[1], reverse=True)
        return results

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def all_keywords(self) -> list:
        """Return a sorted list of all indexed keywords."""
        with self._lock:
            return sorted(self._inverted_index.keys())

    @property
    def total_urls(self) -> int:
        """Total number of unique URLs currently indexed."""
        with self._lock:
            return len(self._url_keyword_freq)

    @property
    def total_keywords(self) -> int:
        """Total number of unique keywords in the index."""
        with self._lock:
            return len(self._inverted_index)

    def clear(self) -> None:
        """Reset the index to an empty state."""
        with self._lock:
            self._inverted_index.clear()
            self._url_keyword_freq.clear()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self) -> None:
        """Serialise the inverted index to data/index.json."""
        with self._lock:
            # Convert sets → lists for JSON serialisation
            serialisable = {k: sorted(list(v)) for k, v in self._inverted_index.items()}
        save_json(serialisable, INDEX_FILE_PATH)

    def load(self) -> None:
        """Deserialise an existing data/index.json into the inverted index."""
        data = load_json(INDEX_FILE_PATH)
        with self._lock:
            self._inverted_index = {k: set(v) for k, v in data.items()}
