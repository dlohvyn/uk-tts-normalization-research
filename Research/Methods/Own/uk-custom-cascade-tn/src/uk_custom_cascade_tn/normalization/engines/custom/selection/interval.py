"""Greedy and weighted interval scheduling on the same validated hypothesis set."""

from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite
from types import MappingProxyType
from typing import ClassVar, Literal

from .....core.annotations import annotation_snapshot_id
from ....contracts import NormalizationCompatibilityError, NormalizationConfigError
from ....span_detection.atomic import BoundaryIndex
from ....span_detection.contracts import Interval
from ....span_detection.graph import SpanGraph
from ..class_registry import CLASS_REGISTRY
from ..classification import (
    NUMERIC_RULE_SCORE_SCALE,
    CandidateResult,
    Score,
    validate_classification_payload,
)
from ..contracts import DerivationRef, invalid_handoff
from ..detection import validate_boundaries
from .algorithms import greedy, wis
from .contracts import (
    RejectionRecord,
    SelectedSpan,
    SelectionInput,
    SelectionResult,
    SelectionWeight,
    validate_selection,
)

_COEFFICIENTS = ("alpha", "beta", "gamma", "delta", "penalty")
_INCOMPLETE = {"unsupported", "skipped", "error"}


def _rational(value: float) -> Fraction:
    if type(value) is int:
        return Fraction(value)
    if type(value) is float and isfinite(value):
        return Fraction(str(value))
    raise NormalizationConfigError("Selection weights require finite integers or floats.")


@dataclass(frozen=True, slots=True)
class SelectionWeights:
    alpha: int | float = 1
    beta: int | float = 0
    gamma: int | float = 0
    delta: int | float = 0
    penalty: int | float = 0
    class_priorities: Mapping[str, int | float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if any(_rational(getattr(self, field_name)) < 0 for field_name in _COEFFICIENTS):
            raise NormalizationConfigError(
                "Selection coefficients and penalty must be nonnegative."
            )
        priorities = self.class_priorities
        if not isinstance(priorities, Mapping) or any(
            key not in CLASS_REGISTRY.classes for key in priorities
        ):
            raise NormalizationConfigError("Selection priorities require registered TN classes.")
        for value in priorities.values():
            _rational(value)
        object.__setattr__(self, "class_priorities", MappingProxyType(dict(priorities)))

    def weight(self, span: SelectedSpan, quality: Fraction | None) -> SelectionWeight:
        alpha, beta, gamma, delta, penalty = (
            _rational(getattr(self, field_name)) for field_name in _COEFFICIENTS
        )
        composed = any(isinstance(ref, DerivationRef) for ref in span.hypothesis.structural_refs)
        return SelectionWeight(
            alpha * quality if quality is not None else Fraction(),
            beta * composed,
            gamma * (span.end - span.start),
            delta * _rational(self.class_priorities.get(span.hypothesis.class_id, 0)),
            penalty,
        )

    def manifest(self) -> dict:
        return {
            **{name: getattr(self, name) for name in _COEFFICIENTS},
            "class_priorities": dict(self.class_priorities),
        }


def _adapt_score(score: Score) -> Fraction | None:
    if score.kind == "unscored":
        return None
    if score.kind != "heuristic" or score.scale_id != NUMERIC_RULE_SCORE_SCALE:
        raise NormalizationCompatibilityError(
            "UNSUPPORTED_SELECTION_SCORE",
            f"Selection requires heuristic scores on {NUMERIC_RULE_SCORE_SCALE}.",
        )
    return _rational(score.value)


def _overlap_groups[T: (SelectedSpan, CandidateResult)](spans: Sequence[T]) -> list[list[T]]:
    groups: list[list[T]] = []
    right = 0
    for span in sorted(spans, key=lambda x: (x.start, x.end)):
        if not groups or span.start >= right:
            groups.append([])
            right = span.end
        groups[-1].append(span)
        right = max(right, span.end)
    return groups


def _check_input(request: SelectionInput) -> None:
    context, classification, graph, boundaries = (
        request.context,
        request.classification,
        request.graph,
        request.boundaries,
    )
    if context.snapshot.snapshot_id != annotation_snapshot_id(context.text):
        raise NormalizationCompatibilityError("TN_SNAPSHOT_MISMATCH", "Selection source changed.")
    validate_boundaries(context, boundaries)
    if graph is not None and (
        not isinstance(graph, SpanGraph)
        or not graph.is_sealed
        or graph.source_text != context.text
        or graph.boundaries != boundaries
    ):
        raise invalid_handoff("Selection graph does not belong to this source and boundary index.")
    if classification.status != "success" and not (
        classification.status == "partial" and request.upstream_partial
    ):
        raise NormalizationCompatibilityError(
            "TN_CLASSIFICATION_INCOMPLETE", "Classification does not provide a consumable handoff."
        )
    validate_classification_payload(classification, context)


def _unresolved(request: SelectionInput) -> tuple[Interval, ...]:
    if request.classification.status != "partial":
        return ()
    return tuple(
        (group[0].start, max(row.end for row in group))
        for group in _overlap_groups(request.classification.candidates)
        if any(row.status in _INCOMPLETE for row in group)
    )


@dataclass(frozen=True, slots=True)
class IntervalSpanSelector:
    """Select a nonoverlapping subset with WIS or the weight-first Greedy baseline."""

    method_id: Literal["wis", "greedy"] = "wis"
    mode: Literal["full_text", "partitioned"] = "full_text"
    weights: SelectionWeights = field(default_factory=SelectionWeights)
    version: ClassVar[str] = "1"
    requires_graph: ClassVar[bool] = False

    def __post_init__(self) -> None:
        if self.method_id not in ("wis", "greedy") or self.mode not in ("full_text", "partitioned"):
            raise NormalizationConfigError("Unsupported Span Selection method or mode.")
        if not isinstance(self.weights, SelectionWeights):
            raise NormalizationConfigError("Expected SelectionWeights.")

    def manifest(self) -> dict:
        return {
            "mode": self.mode,
            "weights": self.weights.manifest(),
            "score_scale": NUMERIC_RULE_SCORE_SCALE,
            "arithmetic": "exact_rational",
            "tie_break": "weight_coverage_count_coordinates_ids",
        }

    def select(self, request: SelectionInput) -> SelectionResult:
        _check_input(request)
        unresolved = _unresolved(request)
        eligible, rejections = self._eligible(request, unresolved)
        solve = wis if self.method_id == "wis" else greedy
        if self.mode == "partitioned":
            selected = tuple(span for group in _overlap_groups(eligible) for span in solve(group))
        else:
            selected = solve(eligible)
        rejections.extend(_rejected_by_solution(eligible, selected))
        result = SelectionResult(
            snapshot=request.context.snapshot,
            status="partial" if unresolved else "success",
            reason="UNRESOLVED_CLASSIFICATION_REGIONS" if unresolved else None,
            selected=selected,
            unresolved_ranges=unresolved,
            rejections=tuple(
                sorted(rejections, key=lambda x: (x.ref.candidate_id, x.ref.hypothesis_id))
            ),
            objective_value=sum((span.weight.value for span in selected), start=Fraction()),
            optimality_guaranteed=(
                self.method_id == "wis" and not request.upstream_partial and not unresolved
            ),
        )
        validate_selection(result, request)
        return result

    def _eligible(
        self, request: SelectionInput, unresolved: tuple[Interval, ...]
    ) -> tuple[list[SelectedSpan], list[RejectionRecord]]:
        eligible = []
        rejected = []
        for row in request.classification.candidates:
            a, b = row.start, row.end
            for published in row.hypotheses:
                ref, hypothesis = published.ref, published.hypothesis
                if hypothesis.class_id == "NONE":
                    rejected.append(RejectionRecord(ref, "ineligible", "none_label"))
                    continue
                if request.boundaries.is_blocked(a, b) or request.boundaries.crosses(a, b):
                    rejected.append(RejectionRecord(ref, "constraint_violation"))
                    continue
                if BoundaryIndex._intersects(unresolved, a, b):
                    rejected.append(RejectionRecord(ref, "unresolved_region"))
                    continue
                quality = _adapt_score(hypothesis.score) if self.weights.alpha else None
                if quality is None and self.weights.alpha:
                    rejected.append(RejectionRecord(ref, "ineligible", "missing_score"))
                    continue
                span = SelectedSpan(ref, a, b, hypothesis)
                weight = self.weights.weight(span, quality)
                if weight.value <= 0:
                    rejected.append(RejectionRecord(ref, "low_weight"))
                else:
                    eligible.append(SelectedSpan(ref, a, b, hypothesis, weight, quality))
        return eligible, rejected


def _rejected_by_solution(
    eligible: Sequence[SelectedSpan], selected: Sequence[SelectedSpan]
) -> list[RejectionRecord]:
    chosen = {span.ref for span in selected}
    starts = [span.start for span in selected]
    ends = [span.end for span in selected]
    records = []
    for span in eligible:
        if span.ref in chosen:
            continue
        left = bisect_right(ends, span.start)
        right = bisect_left(starts, span.end, lo=left)
        conflicts = selected[left:right]
        if not conflicts:
            raise invalid_handoff("Selection omitted a positive span without a conflict.")
        same = any((other.start, other.end) == (span.start, span.end) for other in conflicts)
        records.append(
            RejectionRecord(
                span.ref,
                "alternative_selected" if same else "overlap_conflict",
                conflicts_with=tuple(other.ref for other in conflicts),
            )
        )
    return records
