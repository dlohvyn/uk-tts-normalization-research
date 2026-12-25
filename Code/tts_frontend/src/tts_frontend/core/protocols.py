"""Structural interfaces shared by processing components."""

from typing import Protocol

from .models import TextDocument


class Processor(Protocol):
    """A component that receives and returns a text document."""

    def process(self, document: TextDocument) -> TextDocument:
        """Process a document and return the result."""
        ...
