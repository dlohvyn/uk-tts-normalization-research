"""Validation for local coordinates and engine result invariants."""

from dataclasses import replace
from typing import Any

from ..core.annotations import validate_layer
from ..core.languages import language_tag
from ..core.offsets import identity_mapping as snapshot_identity_mapping
from ..core.offsets import project_source_ranges, validate_offset_mapping
from .annotation_projection import ExactAnnotationProjection, validate_exact_mapping
from .contracts import (
    EngineFailure,
    Layer,
    NormalizationInput,
    NormalizationResult,
    ProcessingWarning,
    SourceReference,
)

_LAYER_NAMES = ("language_spans", "protected_ranges", "annotations", "tokens")


def identity_mapping(text: str) -> dict[str, Any]:
    return snapshot_identity_mapping(text, "normalization_input")


def validate_input(data: NormalizationInput) -> None:
    if not isinstance(data, NormalizationInput) or not isinstance(data.text, str):
        raise TypeError("normalize expects a str or NormalizationInput with text: str.")
    for name in ("left_context", "right_context"):
        value = getattr(data, name)
        if value is not None and not isinstance(value, str):
            raise TypeError(f"{name} must be str or None.")
    if data.context_language is not None:
        language_tag(data.context_language)
    if data.metadata is not None and not isinstance(data.metadata, dict):
        raise TypeError("metadata must be a dictionary or None.")
    if data.source is not None and (
        not isinstance(data.source, SourceReference)
        or type(data.source.document_start) is not int
        or data.source.document_start < 0
    ):
        raise ValueError("source requires a SourceReference with a nonnegative document_start.")
    for name in _LAYER_NAMES:
        validate_layer(data.text, name, getattr(data, name))


def required_annotations(data: NormalizationInput) -> Layer:
    return [item for item in data.annotations or [] if is_required_annotation(item)]


def is_required_annotation(item: dict[str, Any]) -> bool:
    return item.get("required", item.get("kind") != "block")


def _has_remapped_required(
    input_annotations: Layer, output_annotations: Layer | None, mapping: dict[str, Any] | None
) -> bool:
    remaining = list(output_annotations or [])
    for original in input_annotations:
        payload = _annotation_payload(original)
        for index, output in enumerate(remaining):
            if _annotation_payload(output) == payload and _matches_coordinates(
                original, output, mapping
            ):
                del remaining[index]
                break
        else:
            return False
    return True


def _matches_coordinates(
    original: dict[str, Any],
    output: dict[str, Any],
    mapping: dict[str, Any] | None,
) -> bool:
    start, end = output["start"], output["end"]
    expected = (original["start"], original["end"])
    if mapping is None:
        return (start, end) == expected
    if start != end:
        return project_source_ranges(mapping, start, end) == [expected]
    if expected[0] != expected[1]:
        return False
    anchors = set()
    for segment in mapping["segments"]:
        a, b = segment["output_range"]
        left, right = segment["source_range"]
        if start == a:
            anchors.add(left)
        if start == b:
            anchors.add(right)
        if a < start < b and segment["mode"] == "linear":
            anchors.add(left + start - a)
    return anchors == {expected[0]}


def _annotation_payload(item: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in item.items()
        if key not in {"start", "end", "coordinate_system", "text", "surface"}
    }


def _verified_output(
    layer: Layer | None,
    originals: Layer | None,
    mapping: dict[str, Any],
) -> Layer | None:
    if not layer or not originals:
        return layer
    verified = [
        item
        for item in layer
        if any(
            _annotation_payload(item) == _annotation_payload(original)
            and _matches_coordinates(original, item, mapping)
            for original in originals
        )
    ]
    return verified or None


def exact_output_layers(
    data: NormalizationInput,
    output: str,
    mapping: dict[str, Any],
    require_output: bool,
    *,
    supplied: tuple[Layer | None, Layer | None] | None = None,
) -> tuple[Layer | None, Layer | None, list[ProcessingWarning]]:
    """Project effective layers or independently verify layers supplied by an engine."""
    validate_exact_mapping(mapping, data.text, output)
    if (
        data.annotations is None
        and data.language_spans is None
        and supplied in (None, (None, None))
    ):
        return None, None, []
    projection = ExactAnnotationProjection(data.text, output, mapping)
    warnings = []
    layers = []
    originals = (data.annotations, data.language_spans)
    for index, name in enumerate(("annotations", "language_spans")):
        original = originals[index]
        proposed = supplied[index] if supplied is not None else None
        remaining = list(proposed or ())
        records = []
        validate_layer(data.text, name, original)
        annotation = name == "annotations"
        for item in original or ():
            expected, reason = projection.project(item, annotation=annotation)
            if expected is not None and supplied is not None:
                for pos, actual in enumerate(remaining):
                    if _same_projected_record(actual, expected, identity=output == data.text):
                        remaining.pop(pos)
                        break
                else:
                    expected, reason = None, "no verified output record"
            if expected is None:
                label = f"{name} record {item['id']!r}" if "id" in item else f"{name} record"
                message = f"Could not preserve {label}: {reason}."
                if require_output or (annotation and is_required_annotation(item)):
                    raise EngineFailure("OUTPUT_ANNOTATIONS_LOST", message)
                warnings.append(
                    ProcessingWarning(
                        "ANNOTATIONS_NOT_REMAPPED", message, (item["start"], item["end"])
                    )
                )
            else:
                records.append(expected)
        if remaining:
            raise EngineFailure(
                "OUTPUT_ANNOTATIONS_LOST", "Output layer lacks an exact projection."
            )
        layers.append(records if original is not None or proposed is not None else None)
    return layers[0], layers[1], warnings


def _same_projected_record(actual: dict, expected: dict, *, identity: bool) -> bool:
    for key in ("vowel_offset", "mark_offset"):
        if key in actual and type(actual[key]) is not int:
            return False
    actual_coordinates = actual.get("coordinate_system", "normalized_text")
    if actual_coordinates != "normalized_text" and not (
        identity and actual_coordinates == "normalization_input"
    ):
        return False
    return {key: value for key, value in actual.items() if key != "coordinate_system"} == {
        key: value for key, value in expected.items() if key != "coordinate_system"
    }


def validate_result(
    result: NormalizationResult,
    data: NormalizationInput,
    engine_id: str,
    require_output: bool,
    *,
    exact_annotations: bool = False,
) -> NormalizationResult:
    if not isinstance(result, NormalizationResult):
        raise TypeError("Engine returned an invalid result object.")
    if result.engine_id != engine_id or result.original_text != data.text:
        raise ValueError("Engine ID or original text does not match the request.")
    if not isinstance(result.warnings, list) or any(
        not isinstance(warning, ProcessingWarning) for warning in result.warnings
    ):
        raise TypeError("Engine warnings must be ProcessingWarning records.")
    for warning in result.warnings:
        if warning.input_range is not None:
            start, end = warning.input_range
            if (
                type(start) is not int
                or type(end) is not int
                or not 0 <= start <= end <= len(data.text)
            ):
                raise ValueError("Invalid warning input range.")
    if result.status == "failed":
        if result.normalized_text is not None or any(
            value is not None
            for value in (
                result.offset_mapping,
                result.language_spans,
                result.annotations,
                result.spans,
                result.transformations,
            )
        ):
            raise ValueError("A failed result cannot publish output text or alignment.")
        return result
    output = result.normalized_text
    if result.status not in {"success", "partial", "skipped"} or not isinstance(output, str):
        raise ValueError("Invalid result status or normalized text.")
    if result.status == "skipped" and output != data.text:
        raise ValueError("A skipped result must preserve the exact input.")
    if result.offset_mapping is not None:
        validate_offset_mapping(
            result.offset_mapping,
            len(output),
            len(data.text),
            source="normalization_input",
            allow_insertions=True,
        )
    validate_layer(data.text, "spans", result.spans)
    for span in result.spans or []:
        if "output_start" in span or "output_end" in span:
            validate_layer(
                output,
                "spans",
                [{"start": span.get("output_start"), "end": span.get("output_end")}],
            )
    annotations, language_spans = result.annotations, result.language_spans
    warnings = list(result.warnings)
    if output == data.text:
        annotations = data.annotations if annotations is None else annotations
        language_spans = data.language_spans if language_spans is None else language_spans
    elif result.offset_mapping is None:
        annotations = language_spans = None
    validate_layer(output, "annotations", annotations)
    validate_layer(output, "language_spans", language_spans)
    if exact_annotations:
        if result.offset_mapping is None:
            raise ValueError("Exact annotation projection requires a local mapping.")
        annotations, language_spans, projection_warnings = exact_output_layers(
            data,
            output,
            result.offset_mapping,
            require_output,
            supplied=(annotations, language_spans),
        )
        warnings.extend(warning for warning in projection_warnings if warning not in warnings)
        return replace(
            result, annotations=annotations, language_spans=language_spans, warnings=warnings
        )
    mapping = result.offset_mapping if output != data.text else None
    if mapping is not None:
        annotations = _verified_output(annotations, data.annotations, mapping)
        language_spans = _verified_output(language_spans, data.language_spans, mapping)
    required = required_annotations(data)
    if not _has_remapped_required(required, annotations, mapping) or (
        require_output
        and (
            not _has_remapped_required(data.annotations or [], annotations, mapping)
            or not _has_remapped_required(data.language_spans or [], language_spans, mapping)
        )
    ):
        checked = data.annotations if require_output else required
        ids = ", ".join(
            str(item["id"])
            for item in checked or []
            if "id" in item and not _has_remapped_required([item], annotations, mapping)
        )
        message = "Required output annotations were not preserved."
        if ids:
            message += f" Annotations: {ids}."
        raise EngineFailure("OUTPUT_ANNOTATIONS_LOST", message)
    if output != data.text and (
        not _has_remapped_required(data.annotations or [], annotations, mapping)
        or not _has_remapped_required(data.language_spans or [], language_spans, mapping)
    ):
        warnings.append(
            ProcessingWarning(
                "ANNOTATIONS_NOT_REMAPPED",
                "Some input annotations could not be verified in output coordinates.",
            )
        )
    if annotations is not None:
        annotations = [_output_coordinates(item) for item in annotations]
    if language_spans is not None:
        language_spans = [_output_coordinates(item) for item in language_spans]
    return replace(
        result, annotations=annotations, language_spans=language_spans, warnings=warnings
    )


def _output_coordinates(item: dict[str, Any]) -> dict[str, Any]:
    return {**item, "coordinate_system": "normalized_text"} if "coordinate_system" in item else item
