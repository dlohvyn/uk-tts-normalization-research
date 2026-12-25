"""Adapters for returning processed text to external consumers."""

from .document import DocumentAdapter
from .text import TextOutputAdapter

__all__ = ["DocumentAdapter", "TextOutputAdapter"]
