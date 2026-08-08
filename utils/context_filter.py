"""
context_filter.py
=================
Evaluates contextual relevance of links before enqueuing.
"""

from utils.config import CONTEXT_FILTER_THRESHOLD
from utils.helpers import tokenise
from collections import Counter
import math

class ContextFilter:
    """
    Evaluates whether a discovered link is contextually relevant
    to the overall crawl session topic profile.
    """
    
    def __init__(self, indexer):
        self._indexer = indexer
        
    def is_relevant(self, anchor_text: str, context: str) -> bool:
        """
        Computes cosine similarity between the link's text and the
        global session topic profile from the Indexer.
        Returns True if score > CONTEXT_FILTER_THRESHOLD.
        """
        # If threshold is <= 0, we don't filter anything
        if CONTEXT_FILTER_THRESHOLD <= 0:
            return True
            
        # Combine anchor and context text
        text = f"{anchor_text} {context}"
        tokens = tokenise(text)
        if not tokens:
            return False
            
        link_freq = Counter(tokens)
        
        # Get session topic profile
        # Since retrieving entire _inverted_index keys can be slow if large,
        # we only compute similarity over the words actually present in the link.
        
        dot_product = 0.0
        link_norm = 0.0
        profile_norm = 0.0
        
        with self._indexer._lock:
            # We approximate the "session profile vector" as the document frequency
            # of each term. Terms that appear in more documents have higher weight.
            for token, count in link_freq.items():
                # TF for link
                link_tf = count
                
                # TF for session profile (approx as DF here for simplicity)
                session_tf = len(self._indexer._inverted_index.get(token, set()))
                
                dot_product += link_tf * session_tf
                link_norm += link_tf ** 2
                profile_norm += session_tf ** 2
                
        if link_norm == 0 or profile_norm == 0:
            return False
            
        similarity = dot_product / (math.sqrt(link_norm) * math.sqrt(profile_norm))
        
        return similarity >= CONTEXT_FILTER_THRESHOLD
