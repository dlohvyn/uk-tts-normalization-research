"""Engine independent Stage 03 inputs, outputs and capability declarations."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from ..core.annotations import Layer, ProcessingWarning, SourceReference
from .config import NormalizationConfig

type Status = Literal["success", "partial", "skipped", "failed"]


@dataclass(frozen=True, slots=True)
class NormalizationInput:
    text: str
    context_language: str | None = None
    language_spans: Layer | None = None
    protected_ranges: Layer | None = None
    annotations: Layer | None = None
    tokens: Layer | None = None
    left_context: str | None = None
    right_context: str | None = None
    source: SourceReference | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class NormalizationResult:
    original_text: str
    normalized_text: str | None
    engine_id: str
    status: Status
    warnings: list[ProcessingWarning] = field(default_factory=list)
    spans: Layer | None = None
    transformations: Layer | None = None
    language_spans: Layer | None = None
    annotations: Layer | None = None
    offset_mapping: dict[str, Any] | None = None
    diagnostics: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class EngineCapabilities:
    version: str
    languages: frozenset[str]
    granularity: frozenset[str]
    mixed_language: Literal["none", "limited", "validated"] = "none"
    profiles: frozenset[str] = frozenset()
    input_features: frozenset[str] = frozenset()
    output_features: frozenset[str] = frozenset()
    operations: frozenset[str] = frozenset()
    max_input_length: int | None = None
    length_unit: Literal["code_points", "model_tokens"] | None = None
    runtime: str = "python"
    device: str | None = None
    deterministic: bool | None = None


class TNEngine(Protocol):
    @property
    def engine_id(self) -> str: ...

    @property
    def capabilities(self) -> EngineCapabilities: ...

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult: ...


class NormalizationCompatibilityError(ValueError):
    """The requested input or policy is incompatible with an engine."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class NormalizationConfigError(ValueError):
    """The selected engine or a configuration value is invalid."""


class EngineFailure(RuntimeError):
    """A known engine failure with a safe diagnostic for callers."""

    def __init__(self, code: str, message: str, metadata: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.metadata = metadata
