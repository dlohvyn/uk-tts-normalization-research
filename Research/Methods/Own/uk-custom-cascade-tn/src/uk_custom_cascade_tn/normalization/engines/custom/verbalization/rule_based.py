"""Rule-based Ukrainian natural_tts verbalization."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from .....core.annotations import annotation_snapshot_id
from ....contracts import EngineFailure, NormalizationCompatibilityError, ProcessingWarning
from ....span_detection.graph import SpanGraph
from ..class_registry import CLASS_REGISTRY
from ..context import TNExecutionContext
from ..contracts import HypothesisRef, invalid_handoff
from ..detection import validate_boundaries, validate_interval
from ..selection import SelectedSpan
from ..semantics.numeric import (
    source_readings,
)
from ..semantics.structured import STRUCTURED_FIELDS, structured_reading
from .contracts import (
    SpanStatus,
    ValidationCheck,
    VerbalForm,
    VerbalizationInput,
    VerbalizationResult,
    VerbalizedSpan,
    validate_verbalization,
)
from .uk.agreement import grammar_for
from .uk.numbers import (
    UnavailableReading,
    digits,
)
from .uk.numeric import measure, number
from .uk.structured import verbalize_structure

_POLICY_ID = "uk.natural_tts.v1"
_WORD_FORM = re.compile(r"[а-щьюяєіїґ’]+(?: [а-щьюяєіїґ’]+)*", re.IGNORECASE)
_STRUCTURED_WORD_FORM = re.compile(
    r"[а-щьюяєіїґ’'ʼ‑-]+(?:(?:,? )[а-щьюяєіїґ’'ʼ‑-]+)*", re.IGNORECASE
)


def _validate_input(request: VerbalizationInput) -> None:
    context, selection = request.context, request.selection
    context.snapshot.require(selection.snapshot)
    if context.snapshot.snapshot_id != annotation_snapshot_id(context.text):
        raise NormalizationCompatibilityError(
            "TN_SNAPSHOT_MISMATCH", "Verbalization source changed."
        )
    if selection.status != "success" and not (
        selection.status == "partial" and request.upstream_partial
    ):
        raise NormalizationCompatibilityError(
            "TN_SELECTION_INCOMPLETE", "Selection does not provide a consumable handoff."
        )
    validate_boundaries(context, request.boundaries)
    graph = request.graph
    if graph is not None and (
        not isinstance(graph, SpanGraph)
        or not graph.is_sealed
        or graph.source_text != context.text
        or graph.boundaries != request.boundaries
    ):
        raise invalid_handoff("Verbalization graph does not belong to the bound source.")
    if bool(selection.unresolved_ranges) != (selection.status == "partial"):
        raise invalid_handoff("Partial selection must identify its unresolved regions.")
    for start, end in selection.unresolved_ranges:
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= len(context.text)
        ):
            raise invalid_handoff("Selection supplied an invalid unresolved interval.")

    cursor = 0
    candidate_ids = set()
    for span in selection.selected:
        ref = span.ref
        if not isinstance(ref, HypothesisRef):
            raise invalid_handoff("Verbalization requires a published hypothesis reference.")
        context.snapshot.require(ref.snapshot)
        if (
            not isinstance(ref.candidate_id, str)
            or not ref.candidate_id.strip()
            or not isinstance(ref.hypothesis_id, str)
            or not ref.hypothesis_id.strip()
            or ref.candidate_id in candidate_ids
            or span.hypothesis.class_id == "NONE"
        ):
            raise invalid_handoff("Selection supplied an invalid verbalization reference or class.")
        validate_interval(context.text, request.boundaries, span.start, span.end)
        if span.start < cursor or any(
            span.start < end and start < span.end for start, end in selection.unresolved_ranges
        ):
            raise invalid_handoff("Verbalization requires ordered, resolved, nonoverlapping spans.")
        for structural in span.hypothesis.structural_refs:
            context.snapshot.require(structural.snapshot)
        cursor = span.end
        candidate_ids.add(ref.candidate_id)


@dataclass(frozen=True, slots=True)
class NaturalTTSVerbalizer:
    """The Ukrainian reading policy with local PRESERVE_ORIGINAL recovery."""

    method_id: ClassVar[str] = "uk_natural_tts"
    version: ClassVar[str] = "3"
    requires_graph: ClassVar[bool] = False
    supported_classes: ClassVar[frozenset[str]] = CLASS_REGISTRY.supported_classes

    def verbalize(self, request: VerbalizationInput) -> VerbalizationResult:
        _validate_input(request)
        context = request.context
        spans = []
        warnings = []
        for span in request.selection.selected:
            surface = context.text[span.start : span.end]
            try:
                outcome = self._read(span, surface, context)
            except EngineFailure as error:
                outcome = _preserve(span, surface, "error", error.code)
            spans.append(outcome)
            if outcome.reason is not None:
                warnings.append(
                    ProcessingWarning(
                        outcome.reason,
                        "The selected span has no authorized spoken form.",
                        (span.start, span.end),
                    )
                )
        result = VerbalizationResult(
            snapshot=context.snapshot,
            status="partial" if warnings else "success",
            reason="PRESERVED_ORIGINAL_SPANS" if warnings else None,
            warnings=tuple(warnings),
            spans=tuple(spans),
        )
        validate_verbalization(result, request)
        return result

    def _read(
        self, span: SelectedSpan, surface: str, context: TNExecutionContext
    ) -> VerbalizedSpan:
        hypothesis = span.hypothesis
        class_id = hypothesis.class_id
        if class_id not in self.supported_classes:
            return _preserve(span, surface, "unsupported", "VERBALIZATION_CLASS")
        if not context.supports_ukrainian_span(span.start, span.end):
            return _preserve(span, surface, "unsupported", "VERBALIZATION_LANGUAGE")
        version = hypothesis.schema_version
        if version is not None and version != CLASS_REGISTRY.schema_version:
            return _preserve(span, surface, "unsupported", "VERBALIZATION_SCHEMA")
        try:
            CLASS_REGISTRY.validate(class_id, hypothesis.attributes, version)
        except NormalizationCompatibilityError:
            return _semantic_failure(span, surface)

        structured = class_id in STRUCTURED_FIELDS
        prefix = context.text[max(0, span.start - 100) : span.start]
        suffix = context.text[span.end : span.end + 100]
        if structured:
            reading = structured_reading(surface, prefix, suffix)
            possibilities = [reading[1]] if reading is not None and reading[0] == class_id else []
        else:
            possibilities = source_readings(class_id, surface)
        if not possibilities:
            return _preserve(span, surface, "unsupported", "VERBALIZATION_SOURCE_FORM")
        stored = hypothesis.attributes or {}
        matching = [
            attrs
            for attrs in possibilities
            if all(key in attrs and _same_value(attrs[key], value) for key, value in stored.items())
        ]
        if not matching:
            return _semantic_failure(span, surface)
        if len(matching) > 1:
            return _preserve(span, surface, "abstained", "AMBIGUOUS_VERBALIZATION_VALUE")

        attrs = matching[0]
        semantic = ValidationCheck("semantic_source", "pass", True)
        grammar = None
        try:
            if structured:
                if class_id in {"DURATION", "FRACTION", "MONEY"}:
                    grammar = grammar_for(context.text, span.start, span.end, False)
                spoken = verbalize_structure(
                    class_id,
                    attrs,
                    surface,
                    prefix,
                    suffix,
                    grammar.case if grammar else "nominative",
                )
            elif class_id == "DIGIT":
                spoken = digits(attrs["digits"])
            else:
                grammar = grammar_for(
                    context.text, span.start, span.end, attrs.get("kind") == "range"
                )
                generate = measure if class_id == "MEASURE" else number
                spoken = generate(attrs, surface, grammar)
        except UnavailableReading as error:
            return _preserve(span, surface, "unsupported", str(error), (semantic,))

        pattern = _STRUCTURED_WORD_FORM if structured else _WORD_FORM
        if not isinstance(spoken, str) or pattern.fullmatch(spoken) is None:
            check = ValidationCheck("uk_word_form", "fail", True)
            return _preserve(
                span, surface, "validation_failed", "VERBALIZATION_WORD_FORM", (semantic, check)
            )
        return VerbalizedSpan(
            span.ref,
            span.start,
            span.end,
            surface,
            class_id,
            "verbalized",
            "none",
            VerbalForm(spoken, "uk.natural_tts.structured.v1" if structured else _POLICY_ID),
            (semantic, ValidationCheck("uk_word_form", "pass", True)),
            grammatical_case=grammar.case if grammar else None,
            default_form=grammar.default_form if grammar else False,
        )


def _same_value(expected: object, actual: object) -> bool:
    if isinstance(expected, Mapping):
        return (
            isinstance(actual, Mapping)
            and expected.keys() == actual.keys()
            and all(_same_value(value, actual[key]) for key, value in expected.items())
        )
    if isinstance(expected, tuple):
        return (
            isinstance(actual, tuple)
            and len(expected) == len(actual)
            and all(_same_value(left, right) for left, right in zip(expected, actual, strict=True))
        )
    return type(expected) is type(actual) and expected == actual


def _semantic_failure(span: SelectedSpan, surface: str) -> VerbalizedSpan:
    return _preserve(
        span,
        surface,
        "validation_failed",
        "VERBALIZATION_SOURCE_MISMATCH",
        (ValidationCheck("semantic_source", "fail", True),),
    )


def _preserve(
    span: SelectedSpan,
    surface: str,
    status: SpanStatus,
    reason: str,
    checks: tuple[ValidationCheck, ...] = (),
) -> VerbalizedSpan:
    return VerbalizedSpan(
        span.ref,
        span.start,
        span.end,
        surface,
        span.hypothesis.class_id,
        status,
        "preserve_original",
        checks=checks,
        reason=reason,
    )
