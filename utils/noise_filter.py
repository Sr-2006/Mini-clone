"""
noise_filter.py
===============
Layered noise filtering for extracted links.
"""

import re
from urllib.parse import urlparse, parse_qsl, urlunparse, urlencode
from utils.config import IRRELEVANT_PATTERNS, ALLOWED_DOMAINS, BLOCKED_DOMAINS
from utils.helpers import get_domain

class NoiseFilter:
    """
    Implements layered filtering for URLs to proactively remove noise.
    """
    
    def __init__(self):
        self._seen_normalized = set()
        
    def is_noisy(self, url: str, anchor_text: str, context: str) -> bool:
        """
        Check if the link is noisy based on multiple heuristic layers.
        Returns True if noisy (should be discarded).
        """
        # Layer 1 - Structural regex match
        url_lower = url.lower()
        if any(pattern in url_lower for pattern in IRRELEVANT_PATTERNS):
            return True
            
        # Layer 2 - Domain Scope
        domain = get_domain(url)
        if ALLOWED_DOMAINS and domain not in ALLOWED_DOMAINS:
            return True
        if BLOCKED_DOMAINS and domain in BLOCKED_DOMAINS:
            return True
            
        # Layer 3 - Duplicate Detection (Normalized)
        norm_url = self._normalize_url(url)
        if norm_url in self._seen_normalized:
            return True
        self._seen_normalized.add(norm_url)
        
        # Layer 4 - Semantic (Not enough context/meaning)
        # If anchor + context is extremely short, it might be an icon link or filler
        text_len = len(anchor_text.strip()) + len(context.strip())
        if text_len < 3:
            return True
            
        return False
        
    def _normalize_url(self, url: str) -> str:
        """
        Strips fragments, sorts query parameters, lowers host.
        """
        parsed = urlparse(url)
        # lower host, strip fragment
        scheme = parsed.scheme.lower()
        netloc = parsed.netloc.lower()
        path = parsed.path
        
        # Sort query params
        query = parse_qsl(parsed.query, keep_blank_values=True)
        query.sort()
        sorted_query = urlencode(query)
        
        return urlunparse((scheme, netloc, path, "", sorted_query, ""))
