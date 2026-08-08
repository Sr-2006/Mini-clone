"""
base_parser.py
==============
Abstract base class (interface) for all parser components.

Abstraction Concept: Uses Python's `abc` module to define a contract that every
concrete parser must fulfil.  Callers depend only on this interface, making the
system open for extension (add new parsers) without modifying existing code.
"""

from abc import ABC, abstractmethod


class BaseParser(ABC):
    """
    Abstract base parser – defines the interface every concrete parser must implement.

    Every subclass must override the `parse` method.  Additional shared logic
    (e.g. logging hooks) can be placed here in the future without touching
    individual implementations.

    Interface Contract
    ------------------
    parse(data: any) -> any
        Accept raw input and return structured output.
        The type of *data* and the return value are determined by each concrete
        subclass; Python's duck-typing allows maximum flexibility while the
        abstract method enforces the presence of the method.
    """

    @abstractmethod
    def parse(self, data):
        """
        Parse *data* and return structured output.

        Parameters
        ----------
        data : any
            Raw input to be processed (e.g. HTML string, URL, etc.).

        Returns
        -------
        any
            Parsed / extracted result; type depends on the concrete subclass.

        Raises
        ------
        NotImplementedError
            Raised automatically if a subclass does not override this method.
        """
        ...  # pragma: no cover

    # ------------------------------------------------------------------
    # Shared helper available to all concrete parsers
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"
