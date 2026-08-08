"""
priority_scorer.py
==================
Calculates the priority score of candidate URLs before they are enqueued.
Lower score means higher priority in the queue.
"""

from utils.helpers import get_domain
from utils.config import ALLOWED_DOMAINS

class PriorityScorer:
    """
    Computes a priority score based on heuristics.
    Since queue.PriorityQueue returns the lowest items first,
    a lower score implies higher priority.
    """
    
    def __init__(self):
        # Domain authorities (lower value = higher priority bonus)
        self.authority_boost = {
            ".edu": -5,
            ".gov": -5,
            ".org": -2
        }

    def score(self, url: str, anchor_text: str, context: str, depth: int) -> float:
        """
        Calculate priority score for a link.
        
        Base score is the depth (BFS behavior).
        Bonuses/penalties are applied based on domain, anchor richness, etc.
        """
        score = float(depth * 10)  # Base penalty for depth
        
        # 1. Domain Authority
        domain = get_domain(url)
        for ext, boost in self.authority_boost.items():
            if domain.endswith(ext):
                score += boost
                break
                
        # 2. Anchor Richness (Longer, descriptive anchors usually better)
        # e.g. 'click here' is bad, 'machine learning tutorial' is good
        anchor_len = len(anchor_text.split())
        if 2 <= anchor_len <= 10:
            score -= 2
        elif anchor_len < 2:
            score += 2 # Penalty for very short anchors ("here", "link")
            
        # 3. Context presence
        if len(context.strip()) > 20:
            score -= 1
            
        return score
