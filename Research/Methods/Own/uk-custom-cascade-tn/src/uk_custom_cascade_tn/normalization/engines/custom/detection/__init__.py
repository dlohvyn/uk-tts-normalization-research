"""Custom TN detection stage."""

from .adapter import (
    DetectionAdapter,
)
from .contracts import (
    DetectionHandoff,
    SpanDetector,
    detection_input,
    project_candidates,
    validate_boundaries,
    validate_handoff,
    validate_interval,
)

__all__ = [
    "DetectionAdapter",
    "DetectionHandoff",
    "SpanDetector",
    "detection_input",
    "project_candidates",
    "validate_boundaries",
    "validate_handoff",
    "validate_interval",
]
