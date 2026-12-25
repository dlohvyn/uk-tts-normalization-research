"""Stage 05 adapter for the pipeline's current text snapshot."""

from bisect import bisect_right
from dataclasses import asdict, replace

from ..core import TextDocument
from ..core.annotations import ProcessingWarning, SourceReference
from ..core.offsets import validate_offset_mapping
from ..core.snapshots import bind_layer, current_text_layers, merge_annotations
from .config import PhonemizationConfig
from .contracts import ACUTE, PhonemizationInput, PhonemizationResult
from .tool import PhonemizationTool
from .validation import required

_LOCAL = "phonemization_input"


def _sentences(document: TextDocument) -> list[dict] | None:
    analysis = document.metadata.get("text_analysis", {})
    normalization = document.metadata.get("text_normalization", {})
    if analysis.get("schema_version") == 1 and analysis.get("analyzed_text") == document.text:
        records = [
            {
                "start": item["start"],
                "end": item["end"],
                "context_language": item.get("context_language")
                if item.get("context_source") != "fallback"
                else None,
            }
            for item in analysis.get("sentences", [])
        ]
        return records
    if (
        normalization.get("schema_version") == 1
        and normalization.get("normalized_text") == document.text
    ):
        return [
            {"start": start, "end": end}
            for item in normalization.get("segments", [])
            for start, end in [item["output_range"]]
            if start < end
        ]
    return None


def _stress_insertions(mapping: dict, text: str, upstream: str) -> list[int]:
    validate_offset_mapping(
        mapping, len(text), len(upstream), source="stress_input", allow_insertions=True
    )
    anchors = []
    cursor = 0
    for segment in mapping["segments"]:
        left, right = segment["source_range"]
        start, end = segment["output_range"]
        if left != cursor:
            raise ValueError("Stress mapping must cover the input in order.")
        if segment["mode"] == "linear" and upstream[left:right] == text[start:end]:
            cursor = right
        elif left == right and text[start:end] == ACUTE * (end - start):
            anchors.extend([left] * (end - start))
        else:
            raise ValueError("Stress mapping may only add U+0301 to unchanged input.")
    if cursor != len(upstream):
        raise ValueError("Stress mapping leaves part of the input uncovered.")
    return anchors


def _current_input(
    document: TextDocument,
) -> tuple[PhonemizationInput, list[ProcessingWarning], bool]:
    text = document.text
    stress = document.metadata.get("stress_marking", {})
    if not isinstance(stress, dict):
        raise TypeError("Stress marking metadata must be a dictionary.")
    stress_current = (
        stress.get("schema_version") == 1
        and stress.get("stressed_text") == text
        and isinstance(stress.get("input_text"), str)
    )
    analysis = document.metadata.get("text_analysis", {})
    if not isinstance(analysis, dict):
        raise TypeError("Text analysis metadata must be a dictionary.")
    fresh_analysis = analysis.get("schema_version") == 1 and analysis.get("analyzed_text") == text
    upstream = document
    stress_changed = stress_current and stress["input_text"] != text
    if stress_changed:
        metadata = {key: value for key, value in document.metadata.items() if key != "annotations"}
        if "upstream_annotations" in stress:
            metadata["annotations"] = stress["upstream_annotations"]
        if fresh_analysis:
            metadata.pop("text_analysis")
        upstream = replace(document, text=stress["input_text"], metadata=metadata)
    elif stress_current and isinstance(document.metadata.get("annotations"), list):
        annotations = [
            {**item, "coordinate_system": _LOCAL}
            if isinstance(item, dict)
            and item.get("coordinate_system") == "stressed_text"
            and item.get("snapshot_text") == text
            else item
            for item in document.metadata["annotations"]
        ]
        upstream = replace(document, metadata={**document.metadata, "annotations": annotations})

    layers = current_text_layers(upstream, _LOCAL)
    warnings = [
        warning
        for warning in layers.warnings
        if warning.code != "STALE_LANGUAGE_SPANS_OMITTED"
        or (analysis.get("language_spans") and not fresh_analysis)
    ]
    missing_required = any(required(item) for item in layers.missing_annotations)
    sentences = _sentences(upstream)
    source = replace(layers.source, document_id=document.metadata.get("document_id"))
    spans, annotations, protected = (
        layers.language_spans,
        layers.annotations,
        layers.protected_ranges,
    )
    context = layers.context_language
    marks = None
    metadata = None
    if stress_current:
        marks = bind_layer(stress.get("stress_annotations"), {"stressed_text"}, _LOCAL)
        if stress_changed:
            mapping = stress.get("offset_mapping")
            anchors = _stress_insertions(mapping, text, upstream.text)
            original_mapping = stress.get("input_offset_mapping")
            if original_mapping is not None:
                validate_offset_mapping(
                    original_mapping, len(upstream.text), len(document.original_text)
                )
            metadata = {"stress_input_offset_mapping": original_mapping}
            source = SourceReference(
                document_id=source.document_id,
                coordinate_system="stressed_text",
                snapshot_text=text,
                offset_mapping=mapping,
            )
            spans, annotations, protected = (
                bind_layer(stress.get(key), {"stressed_text"}, _LOCAL)
                for key in ("language_spans", "annotations", "protected_ranges")
            )
            if fresh_analysis:
                context = document.language or analysis.get("primary_language") or context
                spans = bind_layer(analysis.get("language_spans"), {"analyzed_text"}, _LOCAL)
                protected = bind_layer(analysis.get("protected_ranges"), {"analyzed_text"}, _LOCAL)
                fresh_annotations = bind_layer(
                    analysis.get("annotations"), {"analyzed_text"}, _LOCAL
                )
                if fresh_annotations is not None:
                    annotations = merge_annotations(annotations or [], fresh_annotations)
                sentences = _sentences(document)
            elif sentences:
                sentences = [
                    {
                        **item,
                        **{
                            edge: item[edge] + bisect_right(anchors, item[edge])
                            for edge in ("start", "end")
                        },
                    }
                    for item in sentences
                ]
            current = []
            accepted_coordinates = {"stressed_text", _LOCAL}
            if fresh_analysis:
                accepted_coordinates.add("analyzed_text")
                if analysis.get("input_text") == text:
                    accepted_coordinates.add(analysis.get("input_coordinate_system"))
            top = document.metadata.get("annotations")
            if top is not None and (
                not isinstance(top, list) or any(not isinstance(item, dict) for item in top)
            ):
                raise TypeError("Document annotations must be a list of dictionaries.")
            for item in top or []:
                if (
                    item.get("coordinate_system") in accepted_coordinates
                    and item.get("snapshot_text") == text
                ):
                    current.append({**item, "coordinate_system": _LOCAL})
                else:
                    warnings.append(
                        ProcessingWarning(
                            "STALE_ANNOTATIONS_OMITTED",
                            "A top-level annotation has no stressed snapshot.",
                        )
                    )
                    missing_required |= required(item)
            if current:
                annotations = merge_annotations(annotations or [], current)
    elif (
        stress.get("stress_annotations")
        or stress.get("annotations")
        or stress.get("language_spans")
    ):
        warnings.append(
            ProcessingWarning(
                "STALE_STRESS_SNAPSHOT", "Stress layers refer to a different text snapshot."
            )
        )
        missing_required |= any(required(item) for item in stress.get("annotations") or [])
        missing_required |= any(
            item.get("required", True) for item in stress.get("stress_annotations") or []
        )

    return (
        PhonemizationInput(
            text,
            context_language=context,
            language_spans=spans,
            stress_annotations=marks,
            annotations=annotations,
            protected_ranges=protected,
            sentences=sentences,
            source=source,
            metadata=metadata,
        ),
        warnings,
        missing_required,
    )


class Phonemizer:
    """Publish typed units in metadata while keeping the pipeline text available."""

    def __init__(
        self,
        config: PhonemizationConfig | None = None,
        *,
        tool: PhonemizationTool | None = None,
        enabled: bool = True,
    ) -> None:
        self.config = config if config is not None else PhonemizationConfig()
        self.tool = tool if tool is not None else PhonemizationTool()
        self.enabled = enabled

    def process(self, document: TextDocument) -> TextDocument:
        if not self.enabled or not self.config.enabled:
            return document
        if not isinstance(document, TextDocument) or not isinstance(document.text, str):
            raise TypeError("Phonemizer expects a TextDocument with string text.")
        if not isinstance(document.metadata, dict):
            raise TypeError("TextDocument.metadata must be a dictionary.")
        data, warnings, missing_required = _current_input(document)
        if missing_required or (warnings and self.config.stale_annotations_policy == "strict"):
            result = PhonemizationResult(
                data.text,
                [],
                self.config.engine,
                "failed",
                warnings=[
                    ProcessingWarning(
                        "ANNOTATIONS_UNAVAILABLE",
                        "Stage 05 requires current coordinates for these layers.",
                    )
                ],
                metadata={"source": asdict(data.source)},
                annotations=data.annotations,
            )
        else:
            result = self.tool.process(data, self.config)
        state = asdict(replace(result, warnings=[*warnings, *result.warnings]))
        state["schema_version"] = 1
        return replace(document, metadata={**document.metadata, "phonemization": state})
