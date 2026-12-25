"""Plain text output adapter."""

from ..core import TextDocument


class TextOutputAdapter:
    """Return a processed document's current text as a string."""

    def adapt(self, document: TextDocument) -> str:
        """Extract the current text from a document."""
        return document.text
