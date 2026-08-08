"""
html_page.py
============
Derived model class representing a crawled HTML page.

OOP Concept: Inheritance – extends WebPage with HTML-specific attributes
             (title, body text, outbound links, depth in the crawl graph).
"""

from models.webpage import WebPage


class HTMLPage(WebPage):
    """
    Concrete subclass of WebPage that holds all data extracted from an HTML page.

    Inherits the *url* property from WebPage and adds:
      title   – page <title> text
      text    – visible body text (cleaned)
      links   – list of absolute outbound URLs found on the page
      depth   – BFS depth at which this page was discovered
      keywords- list of normalised keyword tokens extracted from the page

    Encapsulation: private attributes exposed through read-only properties.

    Parameters
    ----------
    url : str
        Absolute URL of the HTML page.
    title : str, optional
        Contents of the <title> tag (default: "No Title").
    text : str, optional
        Visible text extracted from the page body.
    links : list[str], optional
        Absolute URLs of all hyperlinks discovered on this page.
    depth : int, optional
        BFS depth level (0 = seed URL).
    keywords : list[str], optional
        Normalised keyword tokens derived from the page text.
    """

    def __init__(
        self,
        url: str,
        title: str = "No Title",
        text: str = "",
        links: list = None,
        depth: int = 0,
        keywords: list = None,
        key_references: list = None,
        semantic_meta: dict = None,
    ) -> None:
        # Call parent constructor to initialise and validate the URL
        super().__init__(url)

        self._title = title or "No Title"
        self._text = text or ""
        self._links = links if links is not None else []
        self._depth = depth
        self._keywords = keywords if keywords is not None else []
        self._key_references = key_references if key_references is not None else []
        self._semantic_meta = semantic_meta if semantic_meta is not None else {}

    # ------------------------------------------------------------------
    # Read-only properties (encapsulation)
    # ------------------------------------------------------------------

    @property
    def title(self) -> str:
        """Page title extracted from <title> tag."""
        return self._title

    @property
    def text(self) -> str:
        """Visible body text of the page."""
        return self._text

    @property
    def links(self) -> list:
        """List of absolute outbound URLs found on the page."""
        return list(self._links)  # return a copy to preserve encapsulation

    @property
    def depth(self) -> int:
        """BFS depth at which this page was discovered."""
        return self._depth

    @property
    def keywords(self) -> list:
        """Normalised keyword tokens for this page."""
        return list(self._keywords)

    @property
    def key_references(self) -> list:
        """High-value key references for this page."""
        return list(self._key_references)

    @property
    def semantic_meta(self) -> dict:
        """Semantic metadata for this page."""
        return dict(self._semantic_meta)

    # ------------------------------------------------------------------
    # Mutator (used by parser pipeline to attach keywords post-creation)
    # ------------------------------------------------------------------

    def set_keywords(self, keywords: list) -> None:
        """Set the keyword list after initial construction."""
        self._keywords = list(keywords)

    def set_key_references(self, key_references: list) -> None:
        """Set the key references list after initial construction."""
        self._key_references = list(key_references)

    def set_semantic_meta(self, semantic_meta: dict) -> None:
        """Set semantic metadata after initial construction."""
        self._semantic_meta = dict(semantic_meta)

    # ------------------------------------------------------------------
    # Representation
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return (
            f"HTMLPage(url={self._url!r}, title={self._title!r}, "
            f"depth={self._depth}, links={len(self._links)}, "
            f"keywords={len(self._keywords)}, key_refs={len(self._key_references)})"
        )
