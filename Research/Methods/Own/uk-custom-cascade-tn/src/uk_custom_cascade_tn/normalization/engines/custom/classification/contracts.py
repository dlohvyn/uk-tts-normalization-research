"""Validated input and hypothesis references for Classification."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from math import isfinite
from typing import Literal, Protocol

from .....core.annotations import annotation_snapshot_id
from ....contracts import NormalizationCompatibilityError
from ....span_detection._immutable import freeze_attributes
from ....span_detection.contracts import (
    AnchorMatch,
    Derivation,
    ExecutionStatus,
    Node,
    ReadOnlyAttributes,
    SpanCandidate,
    StructuralHypothesis,
)
from ....span_detection.graph import SpanGraph
from ..class_registry import CLASS_REGISTRY
from ..context import TNExecutionContext
from ..contracts import (
    AnchorRef,
    ComponentResult,
    DerivationRef,
    GraphConsumer,
    HypothesisRef,
    NodeRef,
    PublishedHypothesis,
    StructuralRef,
    invalid_handoff,
)


def _invalid(message: str) -> NormalizationCompatibilityError:
    return NormalizationCompatibilityError("INVALID_TN_REFERENCE", message)


@dataclass(frozen=True, slots=True)
class CandidateInput:
    candidate_id: str
    start: int
    end: int
    evidence: SpanCandidate | None = None


@dataclass(frozen=True, slots=True)
class ClassificationInput:
    context: TNExecutionContext
    candidates: tuple[CandidateInput, ...]
    graph: SpanGraph | None = None
    detection_status: ExecutionStatus | None = None

    @classmethod
    def standalone(
        cls, context: TNExecutionContext, candidates: Iterable[CandidateInput]
    ) -> ClassificationInput:
        request = cls(context, tuple(candidates))
        request.validate()
        return request

    def validate(self) -> None:
        source = self.context.text
        if self.context.snapshot.snapshot_id != annotation_snapshot_id(source):
            raise NormalizationCompatibilityError(
                "TN_SNAPSHOT_MISMATCH", "Classification source changed."
            )
        if (
            self.detection_status is not None
            and self.detection_status is not ExecutionStatus.SUCCESS
            and self.detection_status is not ExecutionStatus.PARTIAL
        ):
            raise _invalid("Classification needs a consumable Detection result.")
        if self.graph is not None and (
            self.detection_status is None
            or not isinstance(self.graph, SpanGraph)
            or not self.graph.is_sealed
            or self.graph.source_text != source
        ):
            raise _invalid("Classification graph is not sealed on the bound source.")
        ids: set[str] = set()
        for candidate in self.candidates:
            if (
                not isinstance(candidate, CandidateInput)
                or not isinstance(candidate.candidate_id, str)
                or not candidate.candidate_id.strip()
                or candidate.candidate_id in ids
                or type(candidate.start) is not int
                or type(candidate.end) is not int
                or not 0 <= candidate.start < candidate.end <= len(source)
            ):
                mode = "standalone" if self.detection_status is None else "integrated"
                raise _invalid(f"Invalid {mode} Classification candidate identity or interval.")
            evidence = candidate.evidence
            if self.detection_status is None:
                if evidence is not None:
                    raise _invalid(
                        "Standalone Classification cannot claim unbound Detection evidence."
                    )
            elif (
                not isinstance(evidence, SpanCandidate)
                or type(evidence.id) is not int
                or evidence.id < 0
                or candidate.candidate_id != str(evidence.id)
                or (candidate.start, candidate.end) != (evidence.start, evidence.end)
                or evidence.text != source[candidate.start : candidate.end]
            ):
                raise _invalid("Classification candidate disagrees with its Detection evidence.")
            ids.add(candidate.candidate_id)

    def require_graph(self) -> SpanGraph:
        if self.graph is None:
            raise NormalizationCompatibilityError(
                "TN_GRAPH_REQUIRED", "The Classification method requires a sealed graph."
            )
        return self.graph

    def resolve(self, ref: StructuralRef) -> Node | AnchorMatch | Derivation | StructuralHypothesis:
        if not isinstance(ref, (NodeRef, AnchorRef, DerivationRef)):
            raise _invalid("Invalid structural reference type.")
        self.context.snapshot.require(ref.snapshot)
        if type(ref.node_id) is not int or ref.node_id < 0:
            raise _invalid("Invalid detector node ID.")
        graph = self.graph
        try:
            if isinstance(ref, NodeRef) and ref.kind == "node" and graph is not None:
                return graph.get_node(ref.node_id)
            if isinstance(ref, AnchorRef) and ref.kind == "anchor":
                if graph is not None:
                    matches = graph.get_node(ref.node_id).anchor_matches
                else:
                    evidence = self._evidence(ref.node_id)
                    matches = evidence.anchor_matches if evidence is not None else ()
                for match in matches:
                    if match.rule_id == ref.rule_id:
                        return match
            if (
                isinstance(ref, DerivationRef)
                and ref.kind == "derivation"
                and type(ref.derivation_id) is int
                and ref.derivation_id >= 0
            ):
                if graph is not None:
                    derivation = graph.get_derivation(ref.derivation_id)
                    if derivation.parent_id == ref.node_id:
                        return derivation
                else:
                    evidence = self._evidence(ref.node_id)
                    for hypothesis in evidence.hypotheses if evidence is not None else ():
                        if hypothesis.derivation_id == ref.derivation_id:
                            return hypothesis
        except KeyError as error:
            raise _invalid("Unknown detector node or derivation.") from error
        raise _invalid("The structural reference does not resolve in this Classification input.")

    def _evidence(self, node_id: int) -> SpanCandidate | None:
        for candidate in self.candidates:
            if candidate.candidate_id == str(node_id):
                return candidate.evidence
        return None

    def publish_hypotheses[H](
        self, candidate_id: str, validated_hypotheses: Iterable[H]
    ) -> tuple[PublishedHypothesis[H], ...]:
        """Assign IDs to the first published order of already validated immutable hypotheses."""
        if not any(candidate.candidate_id == candidate_id for candidate in self.candidates):
            raise _invalid("Cannot publish hypotheses for an unknown candidate.")
        return tuple(
            PublishedHypothesis(
                HypothesisRef(self.context.snapshot, candidate_id, str(index)), hypothesis
            )
            for index, hypothesis in enumerate(validated_hypotheses)
        )


NUMERIC_RULE_SCORE_SCALE = "uk_numeric_rules.v1"


type CandidateStatus = Literal["classified", "abstained", "unsupported", "skipped", "error"]
type ScoreKind = Literal["probability", "heuristic", "rank", "unscored"]
type ClassCoverage = Literal["returned", "not_evaluated", "unsupported"]


@dataclass(frozen=True, slots=True)
class Score:
    kind: ScoreKind = "unscored"
    value: int | float | None = None
    scale_id: str | None = None

    def validate(self) -> None:
        if self.scale_id is not None and (
            not isinstance(self.scale_id, str) or not self.scale_id.strip()
        ):
            raise invalid_handoff("Classification returned an invalid score scale ID.")
        value = self.value
        finite = type(value) is int or (type(value) is float and isfinite(value))
        match self.kind:
            case "probability" if finite and 0 <= value <= 1:
                return
            case "heuristic" if finite and isinstance(self.scale_id, str) and self.scale_id.strip():
                return
            case "rank" if type(value) is int and value > 0:
                return
            case "unscored" if value is None:
                return
        raise invalid_handoff("Classification returned a score incompatible with its kind.")


@dataclass(frozen=True, slots=True)
class SemanticHypothesis:
    class_id: str
    score: Score = Score()
    attributes: ReadOnlyAttributes | None = None
    structural_refs: tuple[StructuralRef, ...] = ()
    schema_version: str | None = None
    rule_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.attributes is not None:
            object.__setattr__(self, "attributes", freeze_attributes(self.attributes))
        object.__setattr__(self, "structural_refs", tuple(self.structural_refs))
        object.__setattr__(self, "rule_ids", tuple(self.rule_ids))


@dataclass(frozen=True, slots=True)
class CandidateResult:
    candidate_id: str
    start: int
    end: int
    status: CandidateStatus
    hypotheses: tuple[PublishedHypothesis[SemanticHypothesis], ...] = ()
    class_coverage: Mapping[str, ClassCoverage] | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "hypotheses", tuple(self.hypotheses))
        if self.class_coverage is not None:
            object.__setattr__(self, "class_coverage", freeze_attributes(self.class_coverage))


@dataclass(frozen=True, slots=True, kw_only=True)
class ClassificationResult(ComponentResult):
    candidates: tuple[CandidateResult, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidates", tuple(self.candidates))


class SpanClassifier(GraphConsumer, Protocol):
    def classify(self, request: ClassificationInput) -> ClassificationResult: ...


def validate_classification(result: ClassificationResult, request: ClassificationInput) -> None:
    validate_classification_payload(result, request.context, resolve=request.resolve)
    expected = {(item.candidate_id, item.start, item.end) for item in request.candidates}
    actual = {(item.candidate_id, item.start, item.end) for item in result.candidates}
    if actual != expected:
        raise invalid_handoff("Classification must account for the exact input candidates.")


def validate_classification_payload(
    result: ClassificationResult,
    context: TNExecutionContext,
    *,
    resolve: Callable[[StructuralRef], object] | None = None,
) -> None:
    """Validate the published payload with optional access to the source evidence."""
    context.snapshot.require(result.snapshot)
    completed = 0
    candidates = set()
    for item in result.candidates:
        if (
            not isinstance(item.candidate_id, str)
            or not item.candidate_id.strip()
            or item.candidate_id in candidates
            or type(item.start) is not int
            or type(item.end) is not int
            or not 0 <= item.start < item.end <= len(context.text)
        ):
            raise invalid_handoff("Classification published an invalid candidate ID or interval.")
        candidates.add(item.candidate_id)
        if item.status not in ("classified", "abstained", "unsupported", "skipped", "error"):
            raise invalid_handoff("Unknown candidate status.")
        completed += item.status in ("classified", "abstained")
        if (item.status == "classified") != bool(item.hypotheses):
            raise invalid_handoff("Candidate status and hypotheses disagree.")
        ids = {str(index) for index in range(len(item.hypotheses))}
        for entry in item.hypotheses:
            ref, hypothesis = entry.ref, entry.hypothesis
            context.snapshot.require(ref.snapshot)
            if ref.candidate_id != item.candidate_id or ref.hypothesis_id not in ids:
                raise invalid_handoff(
                    "Classification published a duplicate or invalid hypothesis ID."
                )
            ids.remove(ref.hypothesis_id)
            CLASS_REGISTRY.validate(
                hypothesis.class_id, hypothesis.attributes, hypothesis.schema_version
            )
            hypothesis.score.validate()
            for structural_ref in hypothesis.structural_refs:
                if resolve is None:
                    context.snapshot.require(structural_ref.snapshot)
                else:
                    resolve(structural_ref)
    if result.status == "success" and completed == len(result.candidates):
        return
    if result.status == "partial" and 0 < completed < len(result.candidates):
        return
    if result.status == "failed" and result.reason:
        return
    raise invalid_handoff("Classification run status disagrees with candidate outcomes.")
