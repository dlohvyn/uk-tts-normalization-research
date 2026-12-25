"""Verbalization handoff types and authorization of primary replacements."""

from dataclasses import dataclass
from typing import Literal, Protocol

from ....span_detection.atomic import BoundaryBuilder, BoundaryIndex
from ....span_detection.contracts import DetectionConfig
from ....span_detection.graph import SpanGraph
from ..context import TNExecutionContext
from ..contracts import ComponentResult, GraphConsumer, HypothesisRef, invalid_handoff
from ..detection import detection_input
from ..selection import SelectionResult

type SpanStatus = Literal[
    "verbalized", "unsupported", "abstained", "validation_failed", "skipped", "error"
]
type RecoveryAction = Literal["none", "preserve_original", "abort", "fallback_succeeded"]


@dataclass(frozen=True, slots=True)
class VerbalizationInput:
    context: TNExecutionContext
    selection: SelectionResult
    boundaries: BoundaryIndex
    upstream_partial: bool
    graph: SpanGraph | None

    @classmethod
    def standalone(
        cls,
        context: TNExecutionContext,
        selection: SelectionResult,
        *,
        hard_boundaries: tuple[int, ...] = (),
        allow_partial: bool = False,
    ) -> "VerbalizationInput":
        data = detection_input(context, hard_boundaries=hard_boundaries)
        boundaries = BoundaryBuilder().build(data, DetectionConfig())
        return cls(context, selection, boundaries, allow_partial, None)


@dataclass(frozen=True, slots=True)
class VerbalForm:
    text: str
    reading_policy_id: str


@dataclass(frozen=True, slots=True)
class ValidationCheck:
    check_id: str
    status: Literal["pass", "fail", "not_checked", "not_applicable"]
    required: bool


@dataclass(frozen=True, slots=True)
class VerbalizedSpan:
    ref: HypothesisRef
    start: int
    end: int
    original_text: str
    class_id: str
    status: SpanStatus
    recovery: RecoveryAction
    primary: VerbalForm | None = None
    checks: tuple[ValidationCheck, ...] = ()
    reason: str | None = None
    grammatical_case: str | None = None
    default_form: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "checks", tuple(self.checks))


@dataclass(frozen=True, slots=True, kw_only=True)
class VerbalizationResult(ComponentResult):
    spans: tuple[VerbalizedSpan, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "spans", tuple(self.spans))


class SpanVerbalizer(GraphConsumer, Protocol):
    def verbalize(self, request: VerbalizationInput) -> VerbalizationResult: ...


def valid_checks(span: VerbalizedSpan) -> bool:
    return all(
        isinstance(check, ValidationCheck)
        and isinstance(check.check_id, str)
        and bool(check.check_id.strip())
        and type(check.required) is bool
        and check.status in ("pass", "fail", "not_checked", "not_applicable")
        for check in span.checks
    )


def approved_primary(span: VerbalizedSpan) -> bool:
    return (
        span.status == "verbalized"
        and span.recovery in ("none", "fallback_succeeded")
        and isinstance(span.primary, VerbalForm)
        and isinstance(span.primary.text, str)
        and bool(span.primary.text)
        and isinstance(span.primary.reading_policy_id, str)
        and bool(span.primary.reading_policy_id.strip())
        and valid_checks(span)
        and all(
            not check.required or check.status in ("pass", "not_applicable")
            for check in span.checks
        )
    )


def preserves_original(span: VerbalizedSpan) -> bool:
    return (
        span.status in ("unsupported", "abstained", "validation_failed", "skipped", "error")
        and span.recovery == "preserve_original"
        and span.primary is None
    )


def validate_verbalization(result: VerbalizationResult, request: VerbalizationInput) -> None:
    request.context.snapshot.require(result.snapshot)
    selected = request.selection.selected
    if len(selected) != len(result.spans):
        raise invalid_handoff("Verbalization requires one terminal outcome per selected span.")
    preserved = False
    for span, source in zip(result.spans, selected, strict=True):
        request.context.snapshot.require(span.ref.snapshot)
        if (
            span.ref != source.ref
            or type(span.start) is not int
            or type(span.end) is not int
            or (span.start, span.end) != (source.start, source.end)
            or span.original_text != request.context.text[source.start : source.end]
            or span.class_id != source.hypothesis.class_id
        ):
            raise invalid_handoff("Verbalization changed a selected reference, surface or class.")
        if not valid_checks(span):
            raise invalid_handoff("Verbalization returned an invalid validation check.")
        if span.status == "verbalized":
            if not approved_primary(span):
                raise invalid_handoff("The primary form is missing or failed required validation.")
        else:
            if not preserves_original(span):
                raise invalid_handoff(
                    "Verbalization failed without authorized source preservation."
                )
            preserved = True
    if preserved != (result.status == "partial"):
        raise invalid_handoff("Verbalization status disagrees with its recovery actions.")
