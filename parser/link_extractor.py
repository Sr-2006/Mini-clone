"""
link_extractor.py
=================
Concrete implementation of BaseParser that extracts all hyperlinks from HTML.

Converts relative URLs to absolute using the page's own URL as base.
"""

from bs4 import BeautifulSoup
from parser.base_parser import BaseParser
from utils.helpers import normalise_url, is_valid_url


class LinkExtractor(BaseParser):
    """
    Concrete parser that extracts all valid hyperlinks from raw HTML.

    Accepts a dict  {'html': str, 'base_url': str}  and returns a list of
    absolute, de-duplicated, valid HTTP/HTTPS URLs.

    Inherits from BaseParser (abstract interface) and implements `parse`.
    """

    def parse(self, data: dict) -> list:
        """
        Extract all valid hyperlinks from *data['html']*.

        Parameters
        ----------
        data : dict
            Must contain:
              'html'     : str  – raw HTML content of the page.
              'base_url' : str  – absolute URL of the current page (used to
                                  resolve relative hrefs).

        Returns
        -------
        list[dict]
            List of dicts: {'url': str, 'anchor_text': str, 'context': str}
        """
        html = data.get("html", "")
        base_url = data.get("base_url", "")

        if not html or not base_url:
            return []

        try:
            soup = BeautifulSoup(html, "lxml")
        except Exception:
            soup = BeautifulSoup(html, "html.parser")

        seen = set()
        links = []

        for tag in soup.find_all("a", href=True):
            href = tag["href"].strip()
            if not href:
                continue

            absolute = normalise_url(base_url, href)
            if absolute and absolute not in seen:
                seen.add(absolute)
                
                anchor_text = tag.get_text(strip=True)
                
                # Extract surrounding context (e.g., parent tag text)
                parent = tag.parent
                context = ""
                if parent:
                    # Get up to 100 characters of context around the link
                    full_text = parent.get_text(separator=" ", strip=True)
                    # Simple truncation for context
                    if len(full_text) > 200:
                        context = full_text[:200]
                    else:
                        context = full_text

                links.append({
                    "url": absolute,
                    "anchor_text": anchor_text,
                    "context": context
                })

        return links
