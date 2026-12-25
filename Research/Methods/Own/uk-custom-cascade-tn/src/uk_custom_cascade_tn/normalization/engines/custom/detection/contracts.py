"""Detection handoff and protection checks over the bound source."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ....contracts import NormalizationCompatibilityError
from ....span_detection.atomic import BoundaryIndex, DetectionInputValidator
from ....span_detection.contracts import (
    DetectionConfig,
    DetectionInput,
    ExecutionStatus,
    LanguageSpan,
    TerminationReason,
)
from ....span_detection.detector import CandidateExtractor
from ....span_detection.graph import SpanGraph
from ..classification import CandidateInput, ClassificationInput
from ..context import SnapshotRef, TNExecutionContext
from ..contracts import Component, invalid_handoff


@dataclass(frozen=True, slots=True)
class DetectionHandoff:
    context: TNExecutionContext
    status: ExecutionStatus
    termination_reasons: tuple[TerminationReason, ...]
    boundaries: BoundaryIndex
    candidates: tuple[CandidateInput, ...]
    graph: SpanGraph | None

    def classification_input(
        self,
        snapshot: SnapshotRef,
        *,
        requires_graph: bool = False,
        allow_partial: bool = False,
    ) -> ClassificationInput:
        self.context.snapshot.require(snapshot)
        if self.status is ExecutionStatus.FAILED or (
            self.status is ExecutionStatus.PARTIAL and not allow_partial
        ):
            raise NormalizationCompatibilityError(
                "TN_DETECTION_INCOMPLETE", "Detection did not provide a consumable result."
            )
        return ClassificationInput(
            self.context, self.candidates, self.graph if requires_graph else None, self.status
        )

    def validate_edit(self, snapshot: SnapshotRef, start: int, end: int) -> None:
        self.context.snapshot.require(snapshot)
        validate_interval(self.context.text, self.boundaries, start, end)


class SpanDetector(Component, Protocol):
    def detect_bound(
        self, context: TNExecutionContext, request: DetectionInput, config: DetectionConfig
    ) -> DetectionHandoff: ...


def detection_input(
    context: TNExecutionContext, *, hard_boundaries: tuple[int, ...] = ()
) -> DetectionInput:
    return DetectionInputValidator().validate(
        DetectionInput(
            text=context.text,
            language=context.context_language,
            language_spans=tuple(
                LanguageSpan(item["start"], item["end"], item["detected_language"])
                for item in context.language_spans or ()
            ),
            hard_boundaries=hard_boundaries,
            protected_ranges=context.protected_ranges,
        )
    )


def validate_handoff(
    handoff: DetectionHandoff,
    context: TNExecutionContext,
    boundaries: BoundaryIndex,
) -> None:
    if not isinstance(handoff, DetectionHandoff) or not isinstance(handoff.status, ExecutionStatus):
        raise invalid_detection("Detection returned an invalid handoff.")
    context.snapshot.require(handoff.context.snapshot)
    if handoff.context is not context or handoff.boundaries != boundaries:
        raise invalid_detection("Detection changed the bound TN context or boundaries.")
    if (
        not isinstance(handoff.termination_reasons, tuple)
        or not handoff.termination_reasons
        or any(not isinstance(reason, TerminationReason) for reason in handoff.termination_reasons)
    ):
        raise invalid_detection("Detection must report its termination reasons.")
    if handoff.status is ExecutionStatus.FAILED:
        return
    graph = handoff.graph
    if (
        not isinstance(graph, SpanGraph)
        or not graph.is_sealed
        or graph.source_text != context.text
        or graph.boundaries != boundaries
        or not graph.validate().valid
    ):
        raise invalid_detection("Detection requires a valid sealed graph on the bound source.")
    if any(
        not isinstance(candidate, CandidateInput)
        or type(candidate.start) is not int
        or type(candidate.end) is not int
        or candidate.evidence is None
        or type(candidate.evidence.id) is not int
        for candidate in handoff.candidates
    ) or handoff.candidates != project_candidates(graph, boundaries):
        raise invalid_detection("Detection candidates disagree with the sealed graph.")


def invalid_detection(message: str) -> NormalizationCompatibilityError:
    return NormalizationCompatibilityError("INVALID_TN_DETECTION", message)


def project_candidates(graph: SpanGraph, boundaries: BoundaryIndex) -> tuple[CandidateInput, ...]:
    candidates = CandidateExtractor().extract(graph)
    for candidate in candidates:
        validate_interval(graph.source_text, boundaries, candidate.start, candidate.end)
    return tuple(
        CandidateInput(str(candidate.id), candidate.start, candidate.end, candidate)
        for candidate in candidates
    )


def validate_interval(text: str, boundaries: BoundaryIndex, start: int, end: int) -> None:
    if (
        type(start) is not int
        or type(end) is not int
        or not 0 <= start < end <= len(text)
        or boundaries.crosses(start, end)
        or boundaries.is_blocked(start, end)
    ):
        raise NormalizationCompatibilityError(
            "INVALID_TN_INTERVAL", "The interval violates the bound TN input or its protection."
        )


def validate_boundaries(context: TNExecutionContext, boundaries: BoundaryIndex) -> None:
    if (
        not isinstance(boundaries, BoundaryIndex)
        or boundaries.protected_ranges != context.protected_ranges
    ):
        raise invalid_handoff("Boundaries disagree with the bound TN protection.")
    size = len(context.text)
    positions = boundaries.positions
    if (
        not isinstance(positions, tuple)
        or not positions
        or positions[0] != 0
        or positions[-1] != size
        or any(type(pos) is not int for pos in positions)
        or tuple(sorted(set(positions))) != positions
    ):
        raise invalid_handoff("TN requires a canonical boundary index.")
    endpoints = set(positions)
    cursor = 0
    for start, end in boundaries.blocked_character_ranges:
        if (
            type(start) is not int
            or type(end) is not int
            or not cursor <= start < end <= size
            or start not in endpoints
            or end not in endpoints
        ):
            raise invalid_handoff("TN received invalid blocked character ranges.")
        cursor = end
    if any(pos not in endpoints for pair in boundaries.protected_ranges for pos in pair):
        raise invalid_handoff("TN is missing an explicit protection boundary.")
