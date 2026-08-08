"""
webpage.py
==========
Base model class representing a generic web page.

OOP Concept: Base class – stores the URL and provides a common interface
             that derived classes must extend.
"""


class WebPage:
    """
    Base class for any crawled resource.

    Encapsulates the raw URL and exposes a simple string representation.
    All web-resource types (HTML pages, PDFs, images, …) should inherit
    from this class so the crawler can treat them uniformly.

    Attributes
    ----------
    url : str
        The absolute URL of the web resource.
    """

    def __init__(self, url: str) -> None:
        """
        Initialise the WebPage with the given URL.

        Parameters
        ----------
        url : str
            Absolute URL of the resource (must not be empty).
        """
        if not url:
            raise ValueError("WebPage URL must not be empty.")
        self._url = url  # encapsulated attribute

    # ------------------------------------------------------------------
    # Properties (encapsulation)
    # ------------------------------------------------------------------

    @property
    def url(self) -> str:
        """Read-only access to the resource URL."""
        return self._url

    # ------------------------------------------------------------------
    # Dunder helpers
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(url={self._url!r})"

    def __str__(self) -> str:
        return self._url

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WebPage):
            return NotImplemented
        return self._url == other._url

    def __hash__(self) -> int:
        return hash(self._url)
