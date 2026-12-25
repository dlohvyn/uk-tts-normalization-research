"""Read verified analysis and normalization layers for downstream processors."""

from dataclasses import dataclass
from typing import Any

from .annotations import Layer, ProcessingWarning, SourceReference
from .models import TextDocument
from .offsets import identity_mapping, link_normalization_mapping, validate_offset_mapping


@dataclass(frozen=True, slots=True)
class CurrentTextLayers:
    context_language: str | None
    source: SourceReference
    language_spans: Layer | None
    annotations: Layer | None
    protected_ranges: Layer | None
    warnings: list[ProcessingWarning]
    missing_annotations: Layer


def current_text_layers(document: TextDocument, local_coordinates: str) -> CurrentTextLayers:
    text = document.text
    analysis = document.metadata.get("text_analysis", {})
    tn = document.metadata.get("text_normalization", {})
    preprocessing = document.metadata.get("input_preprocessing", {})
    if not all(isinstance(stage, dict) for stage in (analysis, tn, preprocessing)):
        raise TypeError("Upstream snapshot metadata must be dictionaries.")
    analysis_current = analysis.get("schema_version") == 1 and analysis.get("analyzed_text") == text
    tn_current = tn.get("schema_version") == 1 and tn.get("normalized_text") == text
    tn_changed = tn.get("input_text") != tn.get("normalized_text")
    pre_current = (
        preprocessing.get("preprocessed_text") == text
        and preprocessing.get("original_text") == document.original_text
    )
    source = "document_text"
    raw_map = identity_mapping(text, "original_text") if text == document.original_text else None
    annotations = spans = protected = None
    context = document.language
    if analysis_current:
        source = "analyzed_text"
        raw_map = analysis["offset_mapping"]["original_text"]
        spans, annotations = analysis.get("language_spans"), analysis.get("annotations")
        protected = analysis.get("protected_ranges")
        context = context or analysis.get("primary_language")
    elif tn_current:
        source = "normalized_text"
        tn_map, raw_map = tn.get("offset_mapping"), tn.get("input_offset_mapping")
        if not tn_changed or tn_map is not None:
            spans = tn.get("language_spans")
        if (
            not tn_changed
            or tn_map is not None
            or tn.get("annotations_verified_per_segment") is True
        ):
            annotations = tn.get("annotations")
        if tn_changed:
            if tn_map is not None:
                validate_offset_mapping(
                    tn_map,
                    len(text),
                    len(tn["input_text"]),
                    source="normalization_input",
                    allow_insertions=True,
                )
            if raw_map is not None and tn_map is not None:
                validate_offset_mapping(raw_map, len(tn["input_text"]), len(document.original_text))
                raw_map = link_normalization_mapping(tn_map, raw_map)
            else:
                raw_map = None
    elif pre_current:
        source = "preprocessed_text"
        raw_map = preprocessing["offset_mapping"]
        annotations = preprocessing.get("annotations")

    if raw_map is not None:
        validate_offset_mapping(raw_map, len(text), len(document.original_text))

    current_coordinates = {source, local_coordinates}
    if tn_current:
        current_coordinates.add("normalized_text")
        if not tn_changed:
            current_coordinates.add(tn.get("input_coordinate_system", source))
    if analysis_current:
        current_coordinates.add("analyzed_text")
    if pre_current:
        current_coordinates.add("preprocessed_text")
    top = document.metadata.get("annotations")
    current_top, stale_top = _top_annotations(
        top, current_coordinates, text == document.original_text or pre_current
    )
    if current_top is not None:
        annotations = merge_annotations(annotations or [], current_top)

    stale = list(stale_top)
    if not pre_current:
        stale = merge_annotations(stale, preprocessing.get("annotations") or [])
    if not analysis_current:
        stale = merge_annotations(stale, analysis.get("annotations") or [])
    if tn_changed and tn:
        stale = merge_annotations(stale, tn.get("input_annotations") or [])
    available = [_annotation_payload(item) for item in annotations or []]
    missing = []
    for item in stale:
        value = _annotation_payload(item)
        if value in available:
            available.remove(value)
        else:
            missing.append(item)
    warnings = []
    if missing:
        warnings.append(
            ProcessingWarning(
                "STALE_ANNOTATIONS_OMITTED",
                "Some upstream annotations lack current coordinates.",
            )
        )
    if spans is None and (analysis.get("language_spans") or tn_current and tn_changed):
        warnings.append(
            ProcessingWarning(
                "STALE_LANGUAGE_SPANS_OMITTED",
                "No verified language spans are available for the current text.",
            )
        )
    return CurrentTextLayers(
        context if context not in {"und", "zxx", "mul"} else document.language,
        SourceReference(coordinate_system=source, snapshot_text=text, offset_mapping=raw_map),
        bind_layer(spans, current_coordinates, local_coordinates),
        bind_layer(annotations, current_coordinates, local_coordinates),
        bind_layer(protected, current_coordinates, local_coordinates),
        warnings,
        missing,
    )


def _top_annotations(
    top: Layer | None, current_coordinates: set[str], unqualified_current: bool
) -> tuple[Layer | None, Layer]:
    if top is None:
        return None, []
    if not isinstance(top, list) or any(not isinstance(item, dict) for item in top):
        raise TypeError("Document annotations must be a list of dictionaries.")
    current, stale = [], []
    for item in top:
        label = item.get("coordinate_system")
        if label in current_coordinates or label is None and unqualified_current:
            current.append(item)
        else:
            stale.append(item)
    return current if current or not stale else None, stale


def merge_annotations(first: Layer, second: Layer) -> Layer:
    folded = list(first)
    for item in second:
        if not any(
            item.get("start") == previous.get("start")
            and item.get("end") == previous.get("end")
            and _annotation_payload(item) == _annotation_payload(previous)
            for previous in folded
        ):
            folded.append(item)
    return folded


def _annotation_payload(item: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in item.items()
        if key
        not in {
            "start",
            "end",
            "coordinate_system",
            "text",
            "surface",
            "vowel_offset",
            "mark_offset",
        }
    }


def bind_layer(layer: Layer | None, current_coordinates: set[str], label: str) -> Layer | None:
    if layer is None:
        return None
    if not isinstance(layer, list) or any(not isinstance(item, dict) for item in layer):
        raise TypeError("Upstream annotations must be lists of dictionaries.")
    if any(
        "coordinate_system" in item and item["coordinate_system"] not in current_coordinates
        for item in layer
    ):
        raise ValueError("Upstream annotation coordinates do not refer to the current text.")
    return [{**item, "coordinate_system": label} for item in layer]
