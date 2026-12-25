"""Selection handoff types and reference integrity checks."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, Protocol

from ....span_detection.atomic import BoundaryBuilder, BoundaryIndex
from ....span_detection.contracts import DetectionConfig, Interval
from ....span_detection.graph import SpanGraph
from ..classification import ClassificationResult, SemanticHypothesis
from ..context import TNExecutionContext
from ..contracts import ComponentResult, GraphConsumer, HypothesisRef, invalid_handoff
from ..detection import detection_input, validate_interval


@dataclass(frozen=True, slots=True)
class SelectionInput:
    context: TNExecutionContext
    classification: ClassificationResult
    boundaries: BoundaryIndex
    upstream_partial: bool
    graph: SpanGraph | None

    @classmethod
    def standalone(
        cls,
        context: TNExecutionContext,
        classification: ClassificationResult,
        *,
        hard_boundaries: tuple[int, ...] = (),
        allow_partial: bool = False,
    ) -> "SelectionInput":
        data = detection_input(context, hard_boundaries=hard_boundaries)
        boundaries = BoundaryBuilder().build(data, DetectionConfig())
        return cls(
            context,
            classification,
            boundaries,
            allow_partial and classification.status == "partial",
            None,
        )


@dataclass(frozen=True, slots=True)
class SelectionWeight:
    quality: Fraction
    integrity: Fraction
    coverage: Fraction
    priority: Fraction
    penalty: Fraction

    @property
    def value(self) -> Fraction:
        return self.quality + self.integrity + self.coverage + self.priority - self.penalty


@dataclass(frozen=True, slots=True)
class SelectedSpan:
    ref: HypothesisRef
    start: int
    end: int
    hypothesis: SemanticHypothesis
    weight: SelectionWeight | None = None
    adapted_score: Fraction | None = None


type RejectionReason = Literal[
    "ineligible",
    "constraint_violation",
    "low_weight",
    "unresolved_region",
    "alternative_selected",
    "overlap_conflict",
]


@dataclass(frozen=True, slots=True)
class RejectionRecord:
    ref: HypothesisRef
    reason: RejectionReason
    detail: str | None = None
    conflicts_with: tuple[HypothesisRef, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SelectionResult(ComponentResult):
    selected: tuple[SelectedSpan, ...] = ()
    unresolved_ranges: tuple[Interval, ...] = ()
    rejections: tuple[RejectionRecord, ...] = ()
    objective_value: Fraction | None = None
    optimality_guaranteed: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "selected", tuple(self.selected))
        object.__setattr__(self, "rejections", tuple(self.rejections))
        object.__setattr__(self, "unresolved_ranges", tuple(map(tuple, self.unresolved_ranges)))


class SpanSelector(GraphConsumer, Protocol):
    def select(self, request: SelectionInput) -> SelectionResult: ...


def validate_selection(result: SelectionResult, request: SelectionInput) -> None:
    available = {
        item.ref: (candidate.start, candidate.end, item.hypothesis)
        for candidate in request.classification.candidates
        for item in candidate.hypotheses
        if item.hypothesis.class_id != "NONE"
    }
    request.context.snapshot.require(result.snapshot)
    if result.optimality_guaranteed and (request.upstream_partial or result.status != "success"):
        raise invalid_handoff("An incomplete selection cannot claim global optimality.")
    if result.objective_value is not None and (
        any(span.weight is None for span in result.selected)
        or result.objective_value != sum(span.weight.value for span in result.selected)
    ):
        raise invalid_handoff("Selection objective disagrees with the selected weights.")
    if bool(result.unresolved_ranges) != (result.status == "partial"):
        raise invalid_handoff("Partial selection must identify its unresolved regions.")
    for start, end in result.unresolved_ranges:
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= len(request.context.text)
        ):
            raise invalid_handoff("Selection reported an invalid unresolved interval.")
    cursor = 0
    for span in result.selected:
        request.context.snapshot.require(span.ref.snapshot)
        validate_interval(request.context.text, request.boundaries, span.start, span.end)
        if available.pop(span.ref, None) != (span.start, span.end, span.hypothesis):
            raise invalid_handoff("Selected span does not match an eligible published hypothesis.")
        if span.weight is not None and span.weight.value <= 0:
            raise invalid_handoff("Selection chose a nonpositive weight.")
        if span.start < cursor:
            raise invalid_handoff("Selected spans must be sorted and nonoverlapping.")
        if any(span.start < end and start < span.end for start, end in result.unresolved_ranges):
            raise invalid_handoff("Selection authorized an edit inside an unresolved region.")
        cursor = span.end
