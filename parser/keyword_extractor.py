"""
keyword_extractor.py
====================
Concrete implementation of BaseParser that extracts normalised keywords from text.

Normalisation steps:
  1. Lowercase
  2. Remove punctuation / digits using regex
  3. Split into tokens
  4. Filter out very short tokens (< 3 chars)
  5. Remove common English stop-words
"""

import math
from parser.base_parser import BaseParser
from utils.helpers import tokenise
from utils.config import USE_NLP_EXTRACTION
from collections import Counter

try:
    import spacy
    nlp = spacy.load("en_core_web_sm", disable=["parser", "ner"])
    SPACY_AVAILABLE = True
except Exception:
    SPACY_AVAILABLE = False


# ---------------------------------------------------------------------------
# Common English stop-words to discard from the keyword index
# ---------------------------------------------------------------------------
_STOP_WORDS = frozenset({
    "the", "and", "for", "are", "but", "not", "you", "all", "can", "her",
    "was", "one", "our", "out", "day", "get", "has", "him", "his", "how",
    "its", "may", "new", "now", "old", "see", "two", "way", "who", "did",
    "let", "put", "say", "she", "too", "use", "into", "have", "from",
    "with", "this", "that", "they", "been", "also", "more", "will", "than",
    "then", "when", "your", "each", "very", "just", "over", "some", "such",
    "both", "most", "upon", "does", "were", "would", "could", "should",
    "about", "after", "again", "being", "before", "between", "these",
    "those", "other", "there", "while", "where", "which", "their", "what",
    "because", "through", "during", "without", "although", "about", "above",
    "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "aren't", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can't", "cannot", "could",
    "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't",
    "down", "during", "each", "few", "for", "from", "further", "had",
    "hadn't", "has", "hasn't", "have", "haven't", "having", "he", "he'd",
    "he'll", "he's", "her", "here", "here's", "hers", "herself", "him",
    "himself", "his", "how", "how's", "i", "i'm", "i've", "if", "in",
    "into", "is", "isn't", "it", "it's", "its", "itself", "let's", "me",
    "more", "most", "mustn't", "my", "myself", "no", "nor", "not", "of",
    "off", "on", "once", "only", "or", "other", "ought", "our", "ours",
    "ourselves", "out", "over", "own", "same", "shan't", "she", "she'd",
    "she'll", "she's", "should", "shouldn't", "so", "some", "such", "than",
    "that", "that's", "the", "their", "theirs", "them", "themselves",
    "then", "there", "there's", "these", "they", "they'd", "they'll",
    "they're", "they've", "this", "those", "through", "to", "too", "under",
    "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're",
    "we've", "were", "weren't", "what", "what's", "when", "when's", "where",
    "where's", "which", "while", "who", "who's", "whom", "why", "why's",
    "with", "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're",
    "you've", "your", "yours", "yourself", "yourselves"
})


class KeywordExtractor(BaseParser):
    """
    Concrete parser that extracts, normalises, and filters keywords from text.

    Inherits from BaseParser (abstract interface) and implements `parse`.
    """

    def parse(self, data: str, indexer=None) -> tuple:
        """
        Extract meaningful keyword tokens from *data*.

        Parameters
        ----------
        data : str
            Visible text extracted from a web page.
        indexer : Indexer, optional
            The Indexer instance to compute global document frequencies.

        Returns
        -------
        tuple[list[tuple[str, float]], list[str]]
            - List of tuples (keyword, weight).
            - List of key reference strings.
        """
        if not data:
            return [], []

        if USE_NLP_EXTRACTION and SPACY_AVAILABLE:
            doc = nlp(data)
            tokens = []
            for token in doc:
                if token.is_stop or token.is_punct or len(token.text) < 3:
                    continue
                if token.pos_ in ("NOUN", "PROPN", "ADJ"):
                    tokens.append(token.lemma_.lower())
        else:
            raw_tokens = tokenise(data)
            tokens = [tok for tok in raw_tokens if tok not in _STOP_WORDS]

        if not tokens:
            return [], []

        freq = Counter(tokens)
        max_freq = max(freq.values())

        keywords_weighted = []
        key_references = []
        
        N = indexer.total_urls if indexer else 1
        # Avoid zero or negative log issue when indexer has 0 or 1 doc
        N = max(2, N)

        for kw, count in freq.items():
            # TF: Normalized term frequency
            tf = count / max_freq

            # DF: Global document frequency from the indexer
            df = 1
            if indexer:
                with indexer._lock:
                    df = len(indexer._inverted_index.get(kw, set())) + 1
            
            # IDF: Inverse Document Frequency
            idf = math.log10(N / df)
            
            # Final TF-IDF score
            score = tf * idf
            keywords_weighted.append((kw, score))

            # Threshold for Key References (heuristics)
            if score > 0.5 and count > 1:
                key_references.append(kw)

        # Sort descending by score
        keywords_weighted.sort(key=lambda x: x[1], reverse=True)

        return keywords_weighted, key_references
