"""Verify stress-only insertions and derive coordinates from actual edits."""

from bisect import bisect_right
from dataclasses import replace

import regex

from ..core.annotations import Layer, ProcessingWarning, SourceReference, validate_layer
from ..core.languages import language_tag
from ..core.offsets import identity_mapping
from .config import StressMarkingConfig
from .contracts import ACUTE, StressMarkingInput, StressMarkingResult
from .policy import eligible_words

_LAYERS = ("annotations", "language_spans", "protected_ranges")
_VOWELS = frozenset("аеєиіїоуюя")
_GRAPHEME = regex.compile(r"\X")


def validate_input(data: StressMarkingInput) -> None:
    if not isinstance(data, StressMarkingInput) or not isinstance(data.text, str):
        raise TypeError("mark expects a str or StressMarkingInput with text: str.")
    if data.context_language is not None:
        language_tag(data.context_language)
    for name in ("left_context", "right_context"):
        value = getattr(data, name)
        if value is not None and not isinstance(value, str):
            raise TypeError(f"{name} must be str or None.")
    if data.metadata is not None and not isinstance(data.metadata, dict):
        raise TypeError("metadata must be a dictionary or None.")
    source = data.source
    coordinates = "stress_input"
    if source is not None:
        if not isinstance(source, SourceReference) or (
            type(source.document_start) is not int or source.document_start < 0
        ):
            raise ValueError("source requires a SourceReference with a nonnegative document_start.")
        if source.snapshot_text is not None and source.snapshot_text != data.text:
            raise ValueError("Stress annotations refer to a different input snapshot.")
        coordinates = source.coordinate_system
    for name in _LAYERS:
        layer = getattr(data, name)
        validate_layer(data.text, name, layer)
        for item in layer or []:
            if item.get("coordinate_system", coordinates) not in {coordinates, "stress_input"}:
                raise ValueError("Annotation coordinates must refer to the current stress input.")
            if name == "annotations" and item.get("kind") == "language":
                language_tag(item.get("language"))
            if "vowel_offset" in item and not (
                type(item["vowel_offset"]) is int
                and item["start"] <= item["vowel_offset"] < item["end"]
                and data.text[item["vowel_offset"]].lower() in _VOWELS
            ):
                raise ValueError(
                    "Annotation vowel_offset must refer to a vowel inside the annotation."
                )
            if "mark_offset" in item and not (
                type(item["mark_offset"]) is int
                and item["start"] <= item["mark_offset"] < item["end"]
                and data.text[item["mark_offset"]] == ACUTE
            ):
                raise ValueError(
                    "Annotation mark_offset must refer to a U+0301 inside the annotation."
                )


def _insertions(text: str, output: str) -> list[int]:
    """Find additions without stripping user-authored combining marks."""
    anchors = []
    cursor = 0
    for index, character in enumerate(text):
        while cursor < len(output) and output[cursor] == ACUTE and character != ACUTE:
            anchors.append(index)
            cursor += 1
        if cursor == len(output) or output[cursor] != character:
            raise ValueError("Engine changed or removed source characters.")
        cursor += 1
    for character in output[cursor:]:
        if character != ACUTE:
            raise ValueError("Engine appended a character other than U+0301.")
        anchors.append(len(text))
    return anchors


def _stress_annotations(
    data: StressMarkingInput,
    config: StressMarkingConfig,
    anchors: list[int],
    engine_id: str,
) -> Layer:
    if not anchors:
        return []
    vowels = {
        match.end(): match.start()
        for match in _GRAPHEME.finditer(data.text)
        if match[0][0].lower() in _VOWELS
    }
    words = iter(eligible_words(data, config))
    word = next(words, None)
    records = []
    marked_word = None
    for index, anchor in enumerate(anchors):
        while word is not None and word[1] < anchor:
            word = next(words, None)
        if (
            word is None
            or anchor not in vowels
            or not word[0] <= vowels[anchor] < anchor <= word[1]
            or marked_word == word
        ):
            raise ValueError(
                "Engine inserted a stress mark outside an eligible vowel or added multiple marks."
            )
        start, end = word
        vowel = vowels[anchor]
        records.append(
            {
                "start": start + bisect_right(anchors, start),
                "end": end + bisect_right(anchors, end),
                "vowel_offset": vowel + bisect_right(anchors, vowel),
                "mark_offset": anchor + index,
                "source": engine_id,
                "coordinate_system": "stressed_text",
            }
        )
        marked_word = word
    return records


def remap_layer(layer: Layer | None, output: str, anchors: list[int]) -> Layer | None:
    """Attach insertions to the preceding character. Boundary points follow the mark."""
    if layer is None:
        return None
    updated = []
    for item in layer:
        start, end = (p + bisect_right(anchors, p) for p in (item["start"], item["end"]))
        record = {**item, "start": start, "end": end, "coordinate_system": "stressed_text"}
        for key in ("text", "surface"):
            if key in record:
                record[key] = output[start:end]
        for key in ("vowel_offset", "mark_offset"):
            if key in record:
                record[key] += bisect_right(anchors, record[key])
        updated.append(record)
    return updated


def _offset_mapping(text: str, anchors: list[int]) -> dict:
    if not anchors:
        return identity_mapping(text, "stress_input")
    segments = []
    start = 0
    for index, anchor in enumerate(anchors):
        if start < anchor:
            segments.append(
                {
                    "output_range": [start + index, anchor + index],
                    "source_range": [start, anchor],
                    "mode": "linear",
                }
            )
        segments.append(
            {
                "output_range": [anchor + index, anchor + index + 1],
                "source_range": [anchor, anchor],
                "mode": "range",
            }
        )
        start = anchor
    if start < len(text):
        count = len(anchors)
        segments.append(
            {
                "output_range": [start + count, len(text) + count],
                "source_range": [start, len(text)],
                "mode": "linear",
            }
        )
    return {"source": "stress_input", "unit": "unicode_code_points", "segments": segments}


def validate_result(
    data: StressMarkingInput,
    config: StressMarkingConfig,
    engine_id: str,
    result: StressMarkingResult,
) -> StressMarkingResult:
    if not isinstance(result, StressMarkingResult) or (
        result.engine_id != engine_id or result.original_text != data.text
    ):
        raise ValueError("Engine ID or result input does not match the request.")
    if not isinstance(result.stressed_text, str) or result.status not in {
        "success",
        "partial",
        "skipped",
        "failed",
    }:
        raise ValueError("Invalid stress output type or status.")
    if not isinstance(result.warnings, list) or any(
        not isinstance(warning, ProcessingWarning) for warning in result.warnings
    ):
        raise ValueError("Engine warnings must be ProcessingWarning records.")
    if any(
        value is not None and not isinstance(value, dict)
        for value in (result.metadata, result.diagnostics)
    ):
        raise ValueError("Engine metadata and diagnostics must be dictionaries or None.")
    if result.status in {"skipped", "failed"} and result.stressed_text != data.text:
        raise ValueError("Unprocessed output must preserve the input.")
    anchors = _insertions(data.text, result.stressed_text)
    marks = _stress_annotations(data, config, anchors, engine_id)
    return replace(
        result,
        stress_annotations=marks,
        offset_mapping=_offset_mapping(data.text, anchors),
        **{
            name: remap_layer(getattr(data, name), result.stressed_text, anchors)
            for name in _LAYERS
        },
    )
