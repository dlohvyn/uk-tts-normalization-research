"""Sequential reconstruction from bound Selection and Verbalization results."""

from dataclasses import dataclass
from typing import ClassVar

from .....core.annotations import annotation_snapshot_id
from .....core.offsets import project_output_range
from ....annotation_projection import grapheme_boundaries, validate_exact_mapping
from ....contracts import (
    EngineFailure,
    NormalizationCompatibilityError,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
    ProcessingWarning,
)
from ....span_detection._immutable import _thaw
from ....span_detection.contracts import Interval
from ....validation import exact_output_layers, identity_mapping, validate_result
from ..context import TNExecutionContext
from ..contracts import HypothesisRef, invalid_handoff
from ..detection import validate_boundaries
from ..selection import SelectedSpan
from ..verbalization import (
    VerbalizedSpan,
    approved_primary,
    preserves_original,
    valid_checks,
)
from .contracts import (
    AppliedReplacement,
    InvalidReplacementPolicy,
    ReconstructionInput,
    ReconstructionResult,
    SkippedReplacement,
    SkipReason,
)


def identity_reconstruction(context: TNExecutionContext) -> ReconstructionResult:
    return ReconstructionResult(
        snapshot=context.snapshot,
        status="success",
        normalized_text=context.text,
        offset_mapping=identity_mapping(context.text),
        annotations=context.annotations,
        language_spans=context.language_spans,
    )


def _input_data(context: TNExecutionContext) -> NormalizationInput:
    return NormalizationInput(
        context.text,
        annotations=_thaw(context.annotations),
        language_spans=_thaw(context.language_spans),
    )


def _bind(request: ReconstructionInput) -> tuple[tuple[SelectedSpan, VerbalizedSpan], ...]:
    context, selection, verbalization = request.context, request.selection, request.verbalization
    if context.snapshot.snapshot_id != annotation_snapshot_id(context.text):
        raise NormalizationCompatibilityError(
            "TN_SNAPSHOT_MISMATCH", "Reconstruction source changed."
        )
    validate_boundaries(context, request.boundaries)
    context.snapshot.require(selection.snapshot)
    context.snapshot.require(verbalization.snapshot)
    for status in (selection.status, verbalization.status):
        if status != "success" and not (status == "partial" and request.upstream_partial):
            raise invalid_handoff("Reconstruction requires consumable upstream results.")
    if bool(selection.unresolved_ranges) != (selection.status == "partial"):
        raise invalid_handoff("Partial selection requires unresolved ranges.")
    for start, end in selection.unresolved_ranges:
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= len(context.text)
        ):
            raise invalid_handoff("Selection supplied an invalid unresolved range.")

    selected = {}
    for span in selection.selected:
        _require_ref(context, span.ref)
        if span.ref in selected or span.hypothesis.class_id == "NONE":
            raise invalid_handoff("Selection published a duplicate reference or ineligible class.")
        selected[span.ref] = span
    bound = []
    for span in verbalization.spans:
        _require_ref(context, span.ref)
        intent = selected.pop(span.ref, None)
        if intent is None or intent.hypothesis.class_id != span.class_id:
            raise invalid_handoff("Verbalization reference or class does not match Selection.")
        if span.recovery == "abort":
            raise invalid_handoff("An aborted verbalization blocks all replacements.")
        if span.status != "verbalized" and not preserves_original(span):
            raise invalid_handoff("A failed verbalization lacks authorized preservation.")
        bound.append((intent, span))
    if selected:
        raise invalid_handoff("Verbalization omitted a selected reference.")
    if any(preserves_original(span) for _, span in bound) != (verbalization.status == "partial"):
        raise invalid_handoff("Verbalization status disagrees with its recovery actions.")
    return tuple(bound)


def _require_ref(context: TNExecutionContext, ref: HypothesisRef) -> None:
    if (
        not isinstance(ref, HypothesisRef)
        or not isinstance(ref.candidate_id, str)
        or not ref.candidate_id.strip()
        or not isinstance(ref.hypothesis_id, str)
        or not ref.hypothesis_id.strip()
    ):
        raise invalid_handoff("Reconstruction requires a bound hypothesis reference.")
    context.snapshot.require(ref.snapshot)


def _range(span: SelectedSpan, size: int) -> Interval | None:
    start, end = span.start, span.end
    if type(start) is int and type(end) is int and 0 <= start < end <= size:
        return start, end
    return None


def _local_reason(
    request: ReconstructionInput,
    source_range: Interval | None,
    span: VerbalizedSpan,
    edges: frozenset[int],
) -> SkipReason | None:
    if (
        source_range is None
        or type(span.start) is not int
        or type(span.end) is not int
        or (span.start, span.end) != source_range
    ):
        return "invalid_coordinates"
    start, end = source_range
    if span.original_text != request.context.text[start:end]:
        return "source_mismatch"
    if request.boundaries.is_protected(start, end):
        return "protected_range"
    if (
        start not in edges
        or end not in edges
        or request.boundaries.crosses(start, end)
        or request.boundaries.is_blocked(start, end)
        or any(start < right and left < end for left, right in request.selection.unresolved_ranges)
    ):
        return "boundary_violation"
    if preserves_original(span):
        return "preserved_by_verbalization" if valid_checks(span) else "invalid_status"
    if span.recovery not in ("none", "fallback_succeeded"):
        return "invalid_status"
    return None if approved_primary(span) else "invalid_primary"


def _overlapping_refs(intervals: list[tuple[Interval, VerbalizedSpan]]) -> set[HypothesisRef]:
    """Flag every member of each transitive conflict, including preserved intents."""
    conflicts = set()
    group = []
    end = 0
    for (left, right), span in intervals:
        if left >= end:
            if len(group) > 1:
                conflicts.update(group)
            group = []
        group.append(span.ref)
        end = max(end, right)
    if len(group) > 1:
        conflicts.update(group)
    return conflicts


def _plan(
    request: ReconstructionInput,
) -> tuple[list[VerbalizedSpan], tuple[SkippedReplacement, ...]]:
    bound = _bind(request)
    source = request.context.text
    edges = grapheme_boundaries(source) if bound else frozenset()
    intervals = []
    skipped = []
    for selected, span in bound:
        source_range = _range(selected, len(source))
        if source_range is None:
            skipped.append(_skip(span, None, ("invalid_coordinates",)))
        else:
            intervals.append((source_range, span))
    intervals.sort(key=lambda pair: (*pair[0], pair[1].ref.candidate_id, pair[1].ref.hypothesis_id))
    conflicts = _overlapping_refs(intervals)
    accepted = []
    for source_range, span in intervals:
        reason = _local_reason(request, source_range, span, edges)
        reasons = (reason,) if reason is not None else ()
        if span.ref in conflicts:
            reasons += ("overlap",)
        if reasons:
            skipped.append(_skip(span, source_range, reasons))
        else:
            accepted.append(span)
    return accepted, tuple(skipped)


def _skip(
    span: VerbalizedSpan, source_range: Interval | None, reasons: tuple[SkipReason, ...]
) -> SkippedReplacement:
    return SkippedReplacement(span.ref, source_range, span.status, span.recovery, reasons)


def _invalid_skips(skipped: tuple[SkippedReplacement, ...]) -> tuple[SkippedReplacement, ...]:
    return tuple(item for item in skipped if item.reasons != ("preserved_by_verbalization",))


def _applied(span: VerbalizedSpan, start: int, end: int) -> AppliedReplacement:
    assert span.primary is not None
    return AppliedReplacement(
        span.ref,
        span.class_id,
        (span.start, span.end),
        (start, end),
        span.original_text,
        span.primary.text,
    )


def _assemble_edits(
    source: str, spans: list[VerbalizedSpan]
) -> tuple[str, dict, tuple[AppliedReplacement, ...]]:
    if not spans:
        return source, identity_mapping(source), ()

    mapping = identity_mapping("")
    pieces = []
    applied = []
    input_cursor = output_cursor = 0

    def append(start: int, end: int, text: str, mode: str) -> None:
        nonlocal output_cursor
        finish = output_cursor + len(text)
        mapping["segments"].append(
            {
                "source_range": [start, end],
                "output_range": [output_cursor, finish],
                "mode": mode,
            }
        )
        pieces.append(text)
        output_cursor = finish

    for span in spans:
        if input_cursor < span.start:
            append(input_cursor, span.start, source[input_cursor : span.start], "linear")
        assert span.primary is not None
        replacement = span.primary.text
        applied.append(_applied(span, output_cursor, output_cursor + len(replacement)))
        mode = "linear" if replacement == span.original_text else "range"
        append(span.start, span.end, replacement, mode)
        input_cursor = span.end
    if input_cursor < len(source):
        append(input_cursor, len(source), source[input_cursor:], "linear")
    return "".join(pieces), mapping, tuple(applied)


@dataclass(frozen=True, slots=True)
class SequentialTextReconstructor:
    invalid_replacement_policy: InvalidReplacementPolicy = "fail_fast"
    method_id: ClassVar[str] = "sequential"
    version: ClassVar[str] = "1"

    def __post_init__(self) -> None:
        if self.invalid_replacement_policy not in ("fail_fast", "skip_invalid"):
            raise NormalizationConfigError("Unknown invalid replacement policy.")

    def reconstruct(self, request: ReconstructionInput) -> ReconstructionResult:
        accepted, skipped = _plan(request)
        invalid = _invalid_skips(skipped)
        warnings = tuple(
            ProcessingWarning(
                "TN_REPLACEMENT_REJECTED",
                f"Rejected {item.ref.candidate_id}/{item.ref.hypothesis_id}: {', '.join(item.reasons)}.",
                item.source_range,
            )
            for item in invalid
        )
        context = request.context
        if invalid and self.invalid_replacement_policy == "fail_fast":
            return ReconstructionResult(
                snapshot=context.snapshot,
                status="failed",
                reason="INVALID_REPLACEMENTS",
                warnings=warnings,
                skipped_replacements=skipped,
            )
        output, mapping, applied = _assemble_edits(context.text, accepted)
        try:
            annotations, languages, annotation_warnings = exact_output_layers(
                _input_data(context), output, mapping, request.require_output_annotations
            )
        except EngineFailure as error:
            return ReconstructionResult(
                snapshot=context.snapshot,
                status="failed",
                reason=error.code,
                warnings=(*warnings, ProcessingWarning(error.code, str(error))),
                skipped_replacements=skipped,
            )
        return ReconstructionResult(
            snapshot=context.snapshot,
            status="partial" if invalid else "success",
            reason="INVALID_REPLACEMENTS_SKIPPED" if invalid else None,
            warnings=(*warnings, *annotation_warnings),
            normalized_text=output,
            offset_mapping=mapping,
            annotations=annotations,
            language_spans=languages,
            applied_replacements=applied,
            skipped_replacements=skipped,
        )


def project_result(
    result: ReconstructionResult,
    context: TNExecutionContext,
    *,
    engine_id: str,
    require_output: bool,
    request: ReconstructionInput | None,
    invalid_policy: InvalidReplacementPolicy,
) -> NormalizationResult:
    output, mapping = result.normalized_text, _thaw(result.offset_mapping)
    if not isinstance(output, str) or mapping is None:
        raise invalid_handoff("Reconstruction must provide output text and its local mapping.")
    source = context.text
    try:
        validate_exact_mapping(mapping, source, output)
    except ValueError as error:
        raise invalid_handoff("Reconstruction returned an invalid local mapping.") from error

    authorized, skipped = _plan(request) if request is not None else ([], ())
    invalid = _invalid_skips(skipped)
    if invalid and (
        invalid_policy != "skip_invalid"
        or result.status != "partial"
        or result.skipped_replacements != skipped
    ):
        raise invalid_handoff("Reconstruction skipped replacements without authorization.")
    if result.skipped_replacements and result.skipped_replacements != skipped:
        raise invalid_handoff("Reconstruction reported inconsistent skipped replacements.")

    applied = _verify_edits(output, mapping, authorized)
    if result.applied_replacements and result.applied_replacements != applied:
        raise invalid_handoff("Reconstruction reported inconsistent applied replacements.")
    return validate_result(
        NormalizationResult(
            source,
            output,
            engine_id,
            result.status,
            annotations=_thaw(result.annotations),
            language_spans=_thaw(result.language_spans),
            offset_mapping=mapping,
        ),
        _input_data(context),
        engine_id,
        require_output,
        exact_annotations=True,
    )


def _verify_edits(
    output: str, mapping: dict, authorized: list[VerbalizedSpan]
) -> tuple[AppliedReplacement, ...]:
    pending = {(span.start, span.end): span for span in authorized}
    applied = []
    for segment in mapping["segments"]:
        if segment["mode"] == "linear":
            continue
        span = pending.pop(tuple(segment["source_range"]), None)
        a, b = segment["output_range"]
        if span is None or span.primary.text != output[a:b]:
            raise invalid_handoff("Reconstruction output disagrees with the authorized edits.")
        applied.append(_applied(span, a, b))
    for span in pending.values():
        if span.primary.text != span.original_text:
            raise invalid_handoff("Reconstruction omitted an authorized replacement.")
        bounds = project_output_range(mapping, span.start, span.end)
        if bounds is None or output[bounds[0] : bounds[1]] != span.original_text:
            raise invalid_handoff("Reconstruction lost the identity of an authorized replacement.")
        applied.append(_applied(span, *bounds))
    return tuple(sorted(applied, key=lambda item: item.source_range))
