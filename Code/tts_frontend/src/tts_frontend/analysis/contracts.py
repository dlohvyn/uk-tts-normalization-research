"""Replaceable Stage 02 components and their coordinate contracts."""

from dataclasses import dataclass
from typing import Literal, Protocol, TypedDict

type Span = tuple[int, int]


class Annotation(TypedDict, total=False):
    start: int
    end: int
    kind: str
    language: str
    block_type: str


@dataclass(frozen=True, slots=True)
class ProtectedRange:
    start: int
    end: int
    kind: str
    strength: Literal["hard", "soft"] = "hard"
    source: str = "rule"


@dataclass(frozen=True, slots=True)
class Token:
    start: int
    end: int
    kind: str
    script: str


@dataclass(frozen=True, slots=True)
class Evidence:
    language: str = "und"
    source: str = "undetermined"
    confidence: float | None = None


class SentenceSegmenter(Protocol):
    """Return ordered, nonempty sentence ranges in document coordinates."""

    method: str

    def segment(self, text: str, block: Span, protected: list[ProtectedRange]) -> list[Span]: ...


class LanguageDetector(Protocol):
    """Return ranked language tags and model-specific scores for each input."""

    method: str

    def rank(self, texts: list[str]) -> list[list[tuple[str, float]]]: ...


class LanguageResolver(Protocol):
    """Resolve one result per token, given a full sentence and explicit hints."""

    def resolve(
        self,
        text: str,
        sentence: Span,
        tokens: list[Token],
        annotations: list[Annotation],
        protected: list[ProtectedRange],
        default_context: str | None,
    ) -> tuple[list[tuple[Evidence, str]], Evidence]: ...
