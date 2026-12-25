"""Requests and authorized replacement records for Text Reconstruction."""

from dataclasses import dataclass
from typing import Literal, Protocol

from ....span_detection._immutable import freeze_attributes
from ....span_detection.atomic import BoundaryBuilder, BoundaryIndex
from ....span_detection.contracts import DetectionConfig, Interval, ReadOnlyAttributes
from ..context import FrozenLayer, TNExecutionContext
from ..contracts import Component, ComponentResult, HypothesisRef
from ..detection import detection_input
from ..selection import SelectionResult
from ..verbalization import RecoveryAction, SpanStatus, VerbalizationResult

type InvalidReplacementPolicy = Literal["fail_fast", "skip_invalid"]
type SkipReason = Literal[
    "preserved_by_verbalization",
    "invalid_coordinates",
    "source_mismatch",
    "overlap",
    "protected_range",
    "boundary_violation",
    "invalid_primary",
    "invalid_status",
]


@dataclass(frozen=True, slots=True)
class ReconstructionInput:
    context: TNExecutionContext
    selection: SelectionResult
    verbalization: VerbalizationResult
    boundaries: BoundaryIndex
    upstream_partial: bool
    require_output_annotations: bool = False

    @classmethod
    def standalone(
        cls,
        context: TNExecutionContext,
        selection: SelectionResult,
        verbalization: VerbalizationResult,
        *,
        hard_boundaries: tuple[int, ...] = (),
        allow_partial: bool = False,
        require_output_annotations: bool = False,
    ) -> "ReconstructionInput":
        data = detection_input(context, hard_boundaries=hard_boundaries)
        boundaries = BoundaryBuilder().build(data, DetectionConfig())
        return cls(
            context, selection, verbalization, boundaries, allow_partial, require_output_annotations
        )


@dataclass(frozen=True, slots=True)
class AppliedReplacement:
    ref: HypothesisRef
    class_id: str
    source_range: Interval
    output_range: Interval
    original_text: str
    replacement_text: str


@dataclass(frozen=True, slots=True)
class SkippedReplacement:
    ref: HypothesisRef
    source_range: Interval | None
    verbalization_status: SpanStatus
    recovery: RecoveryAction
    reasons: tuple[SkipReason, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReconstructionResult(ComponentResult):
    normalized_text: str | None = None
    offset_mapping: ReadOnlyAttributes | None = None
    annotations: FrozenLayer | None = None
    language_spans: FrozenLayer | None = None
    applied_replacements: tuple[AppliedReplacement, ...] = ()
    skipped_replacements: tuple[SkippedReplacement, ...] = ()

    def __post_init__(self) -> None:
        if self.offset_mapping is not None:
            object.__setattr__(self, "offset_mapping", freeze_attributes(self.offset_mapping))
        for name in ("annotations", "language_spans"):
            layer = getattr(self, name)
            if layer is not None:
                object.__setattr__(self, name, tuple(freeze_attributes(item) for item in layer))
        object.__setattr__(self, "applied_replacements", tuple(self.applied_replacements))
        object.__setattr__(self, "skipped_replacements", tuple(self.skipped_replacements))


class TextReconstructor(Component, Protocol):
    def reconstruct(self, request: ReconstructionInput) -> ReconstructionResult: ...
