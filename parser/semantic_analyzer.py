"""
semantic_analyzer.py
====================
Provides topic modeling, sentiment analysis, and category tagging for extracted text.
"""

from parser.base_parser import BaseParser

try:
    from textblob import TextBlob
    TEXTBLOB_AVAILABLE = True
except ImportError:
    TEXTBLOB_AVAILABLE = False


class SemanticAnalyzer(BaseParser):
    """
    Analyzes raw text to extract semantic metadata.
    """
    
    def __init__(self):
        # Lightweight rule-based category tags
        self.categories = {
            "finance": {"market", "stock", "trade", "investment", "bank", "economy", "money"},
            "health": {"medical", "health", "disease", "treatment", "doctor", "hospital", "patient"},
            "tech": {"software", "hardware", "programming", "code", "ai", "data", "algorithm", "computer"},
            "news": {"breaking", "update", "today", "report", "announced", "officials"},
            "education": {"university", "student", "research", "course", "study", "academic"}
        }

    def parse(self, text: str) -> dict:
        """
        Analyze text and return a semantic_meta dictionary.
        
        Returns:
            dict with keys: topic, sentiment_polarity, subjectivity, category
        """
        meta = {
            "topic": "general",
            "sentiment_polarity": 0.0,
            "subjectivity": 0.0,
            "category": "unknown"
        }
        
        if not text:
            return meta

        # 1. Sentiment Analysis
        if TEXTBLOB_AVAILABLE:
            blob = TextBlob(text)
            meta["sentiment_polarity"] = blob.sentiment.polarity
            meta["subjectivity"] = blob.sentiment.subjectivity
            
        # 2. Category Tagging
        # Very basic approach: count overlap with predefined category terms
        text_lower = text.lower()
        words = set(text_lower.split())
        
        best_category = "unknown"
        max_overlap = 0
        for cat, terms in self.categories.items():
            overlap = len(words.intersection(terms))
            if overlap > max_overlap and overlap > 2:  # at least 3 matching words
                max_overlap = overlap
                best_category = cat
                
        meta["category"] = best_category
        
        # 3. Topic Modeling
        # For a simple implementation without training LDA, we just use the best category
        # If no category, fallback to 'general'
        meta["topic"] = best_category if best_category != "unknown" else "general"

        return meta
