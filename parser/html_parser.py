"""
html_parser.py
==============
Concrete implementation of BaseParser that extracts:
  - The page <title>
  - Visible body text (stripped of scripts, styles, and HTML tags)

Uses BeautifulSoup with lxml for fast, robust HTML parsing.
"""

from bs4 import BeautifulSoup, Comment
from parser.base_parser import BaseParser
from utils.helpers import clean_text


class HTMLParser(BaseParser):
    """
    Concrete parser that extracts title and clean visible text from raw HTML.

    Inherits from BaseParser (abstract interface) and implements `parse`.

    Parameters
    ----------
    html : str
        Raw HTML content of a fetched page.

    Returns (from parse)
    --------------------
    dict with keys:
        'title' : str  – contents of <title> tag (or "No Title")
        'text'  : str  – clean visible body text
    """

    # Tags whose entire content should be discarded
    _DISCARD_TAGS = {
        "script", "style", "head", "meta", "link",
        "noscript", "header", "footer", "nav", "aside",
    }

    def parse(self, data: str) -> dict:
        """
        Parse raw HTML string and return title + clean visible text.

        Parameters
        ----------
        data : str
            Raw HTML content.

        Returns
        -------
        dict
            {'title': str, 'text': str}
        """
        if not data:
            return {"title": "No Title", "text": ""}

        try:
            soup = BeautifulSoup(data, "lxml")
        except Exception:
            # Fallback to the built-in html.parser if lxml is unavailable
            soup = BeautifulSoup(data, "html.parser")

        # ---- Extract title ------------------------------------------------
        title_tag = soup.find("title")
        title = clean_text(title_tag.get_text()) if title_tag else "No Title"

        # ---- Remove unwanted tags -----------------------------------------
        for tag in soup(self._DISCARD_TAGS):
            tag.decompose()

        # Remove HTML comments
        for comment in soup.find_all(string=lambda t: isinstance(t, Comment)):
            comment.extract()

        # ---- Extract visible text -----------------------------------------
        raw_text = soup.get_text(separator=" ")
        text = clean_text(raw_text)

        return {"title": title, "text": text}
