"""Initial output postprocessing component."""

from ..core import TextDocument


class OutputPostprocessor:
    """Placeholder for final formatting of processed text."""

    def process(self, document: TextDocument) -> TextDocument:
        """Pass the document through; no postprocessing is implemented yet."""
        return document
