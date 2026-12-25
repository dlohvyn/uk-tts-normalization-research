"""Engine independent inputs and outputs for lexical stress marking."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from ..core.annotations import Layer, ProcessingWarning, SourceReference
from .config import StressMarkingConfig

type StressStatus = Literal["success", "partial", "skipped", "failed"]

ACUTE = "\u0301"


@dataclass(frozen=True, slots=True)
class StressMarkingInput:
    text: str
    context_language: str | None = None
    language_spans: Layer | None = None
    annotations: Layer | None = None
    protected_ranges: Layer | None = None
    left_context: str | None = None
    right_context: str | None = None
    source: SourceReference | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class StressMarkingResult:
    original_text: str
    stressed_text: str
    engine_id: str
    status: StressStatus
    warnings: list[ProcessingWarning] = field(default_factory=list)
    stress_annotations: Layer | None = None
    language_spans: Layer | None = None
    annotations: Layer | None = None
    protected_ranges: Layer | None = None
    offset_mapping: dict[str, Any] | None = None
    diagnostics: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class StressEngineCapabilities:
    version: str
    languages: frozenset[str]
    mixed_language: bool = False
    uses_language_spans: bool = False
    uses_annotations: bool = False
    uses_context: bool = False
    preserves_existing: bool = False
    stress_symbol: str = ACUTE
    max_input_length: int | None = None
    length_unit: Literal["code_points"] = "code_points"
    local_resources: bool = True
    requires_network: bool = False
    deterministic: bool | None = None


class StressEngine(Protocol):
    @property
    def engine_id(self) -> str: ...

    @property
    def capabilities(self) -> StressEngineCapabilities: ...

    def mark(
        self, input_data: StressMarkingInput, config: StressMarkingConfig
    ) -> StressMarkingResult: ...


class StressEngineFailure(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
