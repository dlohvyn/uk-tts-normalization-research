"""Engine-independent Stage 05 inputs and structured phonetic outputs."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from ..core.annotations import Layer, ProcessingWarning, SourceReference
from ..core.engines import Engine
from .config import PhonemizationConfig

ACUTE = "\u0301"
type Status = Literal["success", "partial", "skipped", "failed"]
type Alignment = Literal["chunk", "word", "phone", "unknown"]
type UnitType = Literal[
    "PHONEMES",
    "RAW_TEXT",
    "PUNCTUATION",
    "WORD_BOUNDARY",
    "SENTENCE_BOUNDARY",
    "PAUSE",
    "NON_SPEECH",
]


@dataclass(frozen=True, slots=True)
class PhonemizationInput:
    text: str
    context_language: str | None = None
    language_spans: Layer | None = None
    stress_annotations: Layer | None = None
    annotations: Layer | None = None
    left_context: str | None = None
    right_context: str | None = None
    source: SourceReference | None = None
    metadata: dict[str, Any] | None = None
    protected_ranges: Layer | None = None
    sentences: Layer | None = None


@dataclass(frozen=True, slots=True)
class PhoneticUnit:
    source_start: int
    source_end: int
    value: str
    unit_type: UnitType
    language: str | None = None
    alphabet: str | None = None
    engine_id: str | None = None
    alignment_level: Alignment = "chunk"
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class PhonemizationResult:
    original_text: str
    units: list[PhoneticUnit]
    engine_id: str
    status: Status
    warnings: list[ProcessingWarning] = field(default_factory=list)
    diagnostics: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    annotations: Layer | None = None

    def render_phonemes(self, *, separator: str) -> str:
        """Join phoneme-only units when they share one alphabet and profile."""
        if self.status != "success" or any(u.unit_type != "PHONEMES" for u in self.units):
            raise ValueError("Rendering requires a successful, phoneme-only result.")
        formats = {(u.alphabet, (u.metadata or {}).get("profile")) for u in self.units}
        if len(formats) > 1:
            raise ValueError("Cannot render mixed transcription alphabets or profiles.")
        return separator.join(unit.value for unit in self.units)


@dataclass(frozen=True, slots=True)
class G2PEngineCapabilities:
    supported_languages: frozenset[str] | None
    output_alphabet: str | None
    transcription_profile: str | None
    supports_explicit_stress: bool = False
    predicts_stress: bool = False
    supports_multilingual: bool = False
    supports_context: bool = False
    preserves_punctuation: bool | None = None
    returns_word_boundaries: bool = False
    alignment_level: Alignment = "chunk"
    deterministic: bool | None = None
    max_input_length: int | None = None
    length_unit: Literal["code_points"] = "code_points"
    override_pattern: str | None = None


class G2PEngine(Engine[G2PEngineCapabilities], Protocol):
    def available(self, language: str, config: PhonemizationConfig) -> bool: ...

    def phonemize(
        self, input_data: PhonemizationInput, config: PhonemizationConfig
    ) -> PhonemizationResult: ...


class G2PEngineError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
