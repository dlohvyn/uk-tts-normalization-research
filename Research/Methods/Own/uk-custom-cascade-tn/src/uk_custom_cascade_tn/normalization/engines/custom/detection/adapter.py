"""Bind an existing graph detector to a Custom TN request."""

from hashlib import sha256

from ....contracts import NormalizationCompatibilityError, NormalizationInput
from ....span_detection._immutable import canonical_json
from ....span_detection.atomic import BoundaryBuilder, BoundaryIndex
from ....span_detection.contracts import (
    DetectionConfig,
    DetectionInput,
    DetectionResult,
    ExecutionStatus,
    SpanDetectionMethod,
)
from ....span_detection.detector import create_default_detector
from ....span_detection.graph import SpanGraph
from ....span_detection.registry import DetectionConfigValidator
from ..classification import CandidateInput
from ..context import TNExecutionContext
from .contracts import DetectionHandoff, detection_input, invalid_detection, project_candidates

_DEFAULT_CONFIG = DetectionConfig()


class DetectionAdapter:
    method_id = "graph_rules"
    version = "3"

    def __init__(self, detector: SpanDetectionMethod | None = None):
        self._validate_graph = detector is not None
        self.catalog_resources_sha256: str | None = None
        if detector is None:
            default = create_default_detector()
            resources = default.resource_registry.snapshot().data
            self.catalog_resources_sha256 = sha256(
                canonical_json(resources).encode("ascii")
            ).hexdigest()
            detector = default
        self._detector = detector

    def detect(
        self,
        data: NormalizationInput,
        config: DetectionConfig = _DEFAULT_CONFIG,
        *,
        hard_boundaries: tuple[int, ...] = (),
    ) -> DetectionHandoff:
        context = TNExecutionContext.from_input(data)
        config = DetectionConfigValidator().validate(config)
        return self.detect_bound(
            context, detection_input(context, hard_boundaries=hard_boundaries), config
        )

    def detect_bound(
        self, context: TNExecutionContext, request: DetectionInput, config: DetectionConfig
    ) -> DetectionHandoff:
        boundaries = BoundaryBuilder().build(request, config)
        result = self._detector.detect(request, config)
        if not isinstance(result, DetectionResult) or not isinstance(
            result.status, ExecutionStatus
        ):
            raise NormalizationCompatibilityError(
                "INVALID_TN_DETECTION", "The detector returned an invalid result."
            )
        graph = result.graph
        if result.source_text != context.text or (
            isinstance(graph, SpanGraph) and graph.source_text != context.text
        ):
            raise NormalizationCompatibilityError(
                "TN_SNAPSHOT_MISMATCH", "The detection result belongs to a different text snapshot."
            )
        candidates = ()
        if result.status is ExecutionStatus.FAILED:
            graph = None
        else:
            if (
                not isinstance(graph, SpanGraph)
                or not graph.is_sealed
                or graph.boundaries != boundaries
                or graph.tokens != result.tokens
                or (self._validate_graph and not graph.validate().valid)
            ):
                raise NormalizationCompatibilityError(
                    "INVALID_TN_DETECTION", "Detection requires a valid sealed graph."
                )
            candidates = _project(result, graph, boundaries)
        return DetectionHandoff(
            context,
            result.status,
            tuple(result.diagnostics.termination_reasons),
            boundaries,
            candidates,
            graph,
        )


def _project(
    result: DetectionResult, graph: SpanGraph, boundaries: BoundaryIndex
) -> tuple[CandidateInput, ...]:
    projected = project_candidates(graph, boundaries)
    expected = tuple(item.evidence for item in projected)
    candidates = result.get_candidates()
    if (
        candidates != expected
        or result.candidate_ids != tuple(candidate.id for candidate in expected)
        or any(type(candidate.id) is not int for candidate in candidates)
        or any(type(node_id) is not int for node_id in result.candidate_ids)
    ):
        raise invalid_detection("Detection candidates disagree with the sealed graph.")
    return projected
