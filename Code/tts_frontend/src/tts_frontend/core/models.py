"""Shared data structures used by the processing pipeline."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TextDocument:
    """Text and metadata passed between processing components."""

    original_text: str
    text: str
    language: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_text(cls, text: str, *, language: str | None = None) -> "TextDocument":
        """Create a document while retaining the input as its original text."""
        return cls(original_text=text, text=text, language=language)
