"""Adapt pipeline documents to standalone normalization requests."""

from dataclasses import asdict, replace
from typing import Any

from ..core import TextDocument
from ..core.annotations import annotation_snapshot_id
from ..core.offsets import identity_mapping as snapshot_identity_mapping
from ..core.offsets import validate_offset_mapping
from .config import NormalizationConfig
from .contracts import (
    Layer,
    NormalizationCompatibilityError,
    NormalizationInput,
    NormalizationResult,
    SourceReference,
)
from .protection import EXPLICIT_TN_PROTECTION, is_tn_protection
from .tool import TextNormalizationTool
from .validation import identity_mapping, is_required_annotation, validate_input


class NormalizationPipelineError(RuntimeError):
    def __init__(self, result: NormalizationResult):
        message = result.warnings[-1].message if result.warnings else "Engine returned failed."
        super().__init__(f"{result.engine_id}: {message}")
        self.result = result


class TextNormalizer:
    """Run one request per analyzed sentence, or a single request for plain input."""

    def __init__(
        self,
        config: NormalizationConfig | None = None,
        *,
        tool: TextNormalizationTool | None = None,
        enabled: bool = True,
    ) -> None:
        self.config = config if config is not None else NormalizationConfig()
        self.tool = tool if tool is not None else TextNormalizationTool()
        self.enabled = enabled

    def process(self, document: TextDocument) -> TextDocument:
        if not self.enabled:
            return document
        if not isinstance(document, TextDocument) or not isinstance(document.text, str):
            raise TypeError("TextNormalizer expects a TextDocument with string text.")
        analysis = document.metadata.get("text_analysis")
        preprocessed = document.metadata.get("input_preprocessing", {})
        if analysis is not None and (
            analysis.get("schema_version") != 1 or analysis.get("analyzed_text") != document.text
        ):
            raise ValueError("Text analysis offsets do not refer to the current input text.")
        if analysis is not None:
            source_name = "analyzed_text"
            source_mapping = analysis["offset_mapping"]["original_text"]
            annotations = analysis["annotations"]
        elif (
            preprocessed.get("preprocessed_text") == document.text
            and preprocessed.get("original_text") == document.original_text
        ):
            source_name = "preprocessed_text"
            source_mapping = preprocessed["offset_mapping"]
            annotations = preprocessed.get("annotations", document.metadata.get("annotations"))
        else:
            if preprocessed.get("annotations"):
                raise ValueError("Stage 01 annotations refer to a different input snapshot.")
            source_name = "document_text"
            source_mapping = (
                snapshot_identity_mapping(document.text, "original_text")
                if document.text == document.original_text
                else None
            )
            annotations = document.metadata.get("annotations")
        if source_mapping is not None:
            validate_offset_mapping(source_mapping, len(document.text), len(document.original_text))
        validate_input(NormalizationInput(document.text, annotations=annotations))
        if any(a.get("coordinate_system", source_name) != source_name for a in annotations or []):
            raise ValueError(
                "Annotation coordinates must refer to the current normalization input."
            )
        sentences = (
            analysis["sentences"]
            if analysis is not None
            else [{"start": 0, "end": len(document.text), "context_language": document.language}]
        )
        # Unsegmented whitespace in an analyzed document is preserved as a separator.
        if analysis is not None and not sentences and not document.text:
            sentences = [{"start": 0, "end": 0, "context_language": document.language}]
        return self._process_sentences(
            document, sentences, analysis, annotations, source_name, source_mapping
        )

    def _process_sentences(
        self,
        document: TextDocument,
        sentences: Layer,
        analysis: dict[str, Any] | None,
        annotations: Layer | None,
        source_name: str,
        source_mapping: dict[str, Any] | None,
    ) -> TextDocument:
        text = document.text
        managed = document.metadata.get("annotation_input")
        config = (
            replace(self.config, granularity="sentence") if analysis is not None else self.config
        )
        if managed and managed["on_unmapped_required"] is not None:
            config = replace(
                config, unsupported_required_annotation_policy=managed["on_unmapped_required"]
            )
        request_annotations = annotations
        if (
            annotations
            and any("snapshot_id" in item or "snapshot_text" in item for item in annotations)
            and EXPLICIT_TN_PROTECTION
            in self.tool.registry.describe_engine(config.engine).operations
        ):
            snapshot_id = annotation_snapshot_id(text)
            if any(
                item.get("snapshot_id", snapshot_id) != snapshot_id
                or item.get("snapshot_text", text) != text
                for item in annotations
            ):
                raise NormalizationCompatibilityError(
                    "TN_SNAPSHOT_MISMATCH", "An annotation does not belong to the document."
                )
            request_annotations = [
                {
                    key: value
                    for key, value in item.items()
                    if key not in {"snapshot_id", "snapshot_text"}
                }
                for item in annotations
            ]
        requests, unassigned = _requests(
            document, sentences, analysis, request_annotations, source_name, source_mapping
        )
        state = {
            "schema_version": 1,
            "input_text": text,
            "input_coordinate_system": source_name,
            "input_annotations": annotations,
            "input_offset_mapping": source_mapping,
            "upstream_annotations": None,
        }
        required_outside = [
            item
            for item in unassigned
            if is_required_annotation(item) or config.require_output_annotations
        ]
        explicit_outside = []
        if config.engine != "identity" and not config.require_output_annotations:
            explicit_outside = [
                item
                for item in unassigned
                if not is_required_annotation(item) and is_tn_protection(item)
            ]
            if (
                explicit_outside
                and EXPLICIT_TN_PROTECTION
                in self.tool.registry.describe_engine(config.engine).operations
            ):
                required_outside.extend(explicit_outside)
            else:
                explicit_outside = []
        if required_outside and config.engine != "identity":
            ids = ", ".join(str(item["id"]) for item in required_outside if "id" in item)
            if config.unsupported_required_annotation_policy == "strict":
                message = (
                    "An explicit TN exclusion crosses or is outside a sentence."
                    if explicit_outside
                    else "Required annotation crosses or is outside a sentence."
                )
                if ids:
                    message += f" Annotations: {ids}."
                raise NormalizationCompatibilityError("UNASSIGNED_REQUIRED_ANNOTATION", message)
            # Preserve the whole document when there is no safe output coordinate for a required hint.
            return replace(
                document,
                metadata={
                    **document.metadata,
                    "text_normalization": {
                        **state,
                        "normalized_text": text,
                        "status": "skipped",
                        "segments": [],
                        "annotations": annotations,
                        "language_spans": _shift(analysis["language_spans"], 0, "normalized_text")
                        if analysis is not None
                        else None,
                        "offset_mapping": identity_mapping(text),
                        "warnings": [{"code": "UNASSIGNED_REQUIRED_ANNOTATION"}],
                    },
                },
            )

        records, pieces, mapping, output_annotations, output_languages = [], [], [], [], []
        complete_mapping, complete_annotations, complete_languages = True, not unassigned, True
        input_cursor = output_cursor = 0

        def append_gap(end: int) -> None:
            nonlocal input_cursor, output_cursor
            if end > input_cursor:
                pieces.append(text[input_cursor:end])
                stop = output_cursor + end - input_cursor
                mapping.append(
                    {
                        "source_range": [input_cursor, end],
                        "output_range": [output_cursor, stop],
                        "mode": "linear",
                    }
                )
                input_cursor, output_cursor = end, stop

        for data in requests:
            start = data.source.document_start
            append_gap(start)
            result = self.tool.normalize(data, config)
            output = result.normalized_text
            if output is None:
                raise NormalizationPipelineError(result)
            end, stop = start + len(data.text), output_cursor + len(output)
            pieces.append(output)
            local_mapping = result.offset_mapping
            if local_mapping is None and output == data.text:
                local_mapping = identity_mapping(data.text)
            if local_mapping is None:
                complete_mapping = False
            else:
                for segment in local_mapping["segments"]:
                    mapping.append(
                        {
                            "source_range": [i + start for i in segment["source_range"]],
                            "output_range": [i + output_cursor for i in segment["output_range"]],
                            "mode": segment["mode"],
                        }
                    )
            if data.annotations and result.annotations is None:
                complete_annotations = False
            if data.language_spans and result.language_spans is None:
                complete_languages = False
            output_annotations.extend(
                _shift(result.annotations or [], output_cursor, "normalized_text")
            )
            output_languages.extend(
                _shift(result.language_spans or [], output_cursor, "normalized_text")
            )
            records.append(
                {
                    "input_range": [start, end],
                    "output_range": [output_cursor, stop],
                    "segment_id": data.source.segment_id,
                    "result": asdict(result),
                }
            )
            input_cursor, output_cursor = end, stop
        append_gap(len(text))
        output = "".join(pieces)
        statuses = {record["result"]["status"] for record in records}
        status = (
            "skipped"
            if statuses == {"skipped"} or not statuses
            else "success"
            if statuses == {"success"}
            else "partial"
        )
        state.update(
            {
                "status": status,
                "normalized_text": output,
                "offset_mapping": {
                    "source": "normalization_input",
                    "unit": "unicode_code_points",
                    "segments": mapping,
                }
                if complete_mapping
                else None,
                "segments": records,
                "language_spans": output_languages
                if analysis is not None and complete_languages
                else None,
                "annotations": (
                    annotations
                    if output == text
                    else output_annotations
                    if complete_annotations or managed
                    else None
                )
                if annotations is not None
                else None,
                "warnings": [{"code": "UNASSIGNED_ANNOTATIONS_NOT_REMAPPED"}]
                if unassigned and output != text
                else [],
            }
        )
        if managed and state["annotations"] is not None:
            state["annotations_verified_per_segment"] = True
        metadata = {**document.metadata, "text_normalization": state}
        if output != text and "annotations" in metadata:
            # Top-level annotations referred to the input. Keep them with that input snapshot.
            state["upstream_annotations"] = metadata.pop("annotations")
        return replace(document, text=output, metadata=metadata)


def _shift(layer: Layer, offset: int, coordinates: str) -> Layer:
    return [
        {
            **item,
            "start": item["start"] + offset,
            "end": item["end"] + offset,
            "coordinate_system": coordinates,
            **{
                key: item[key] + offset
                for key in ("vowel_offset", "mark_offset")
                if type(item.get(key)) is int
            },
        }
        for item in layer
    ]


def _requests(
    document: TextDocument,
    sentences: Layer,
    analysis: dict[str, Any] | None,
    annotations: Layer | None,
    source_name: str,
    source_mapping: dict[str, Any] | None,
) -> tuple[list[NormalizationInput], Layer]:
    text = document.text
    requests, assigned = [], set()
    cursor = 0
    for index, sentence in enumerate(sentences):
        start, end = sentence["start"], sentence["end"]
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= cursor <= start <= end <= len(text)
        ):
            raise ValueError("Sentence ranges must be ordered and belong to the analyzed text.")
        cursor = end
        layers = {}
        if analysis is not None and "id" in sentence:
            for name, key in (
                ("tokens", "token_range"),
                ("protected_ranges", "protected_range"),
                ("language_spans", "language_span_range"),
            ):
                left, right = sentence[key]
                layers[name] = _shift(analysis[name][left:right], -start, "normalization_input")
        local = []
        for position, item in enumerate(annotations or []):
            if position not in assigned and start <= item["start"] <= item["end"] <= end:
                assigned.add(position)
                local.append(item)
        left_context = None
        if index:
            previous = sentences[index - 1]
            left_context = text[previous["start"] : previous["end"]]
        right_context = None
        if index + 1 < len(sentences):
            following = sentences[index + 1]
            right_context = text[following["start"] : following["end"]]
        context = sentence["context_language"]
        if sentence.get("context_source") == "fallback":
            context = document.language
        requests.append(
            NormalizationInput(
                text[start:end],
                context_language=context,
                annotations=_shift(local, -start, "normalization_input")
                if annotations is not None
                else None,
                left_context=left_context,
                right_context=right_context,
                source=SourceReference(
                    document_id=document.metadata.get("document_id"),
                    segment_id=sentence.get("id"),
                    document_start=start,
                    coordinate_system=source_name,
                    offset_mapping=source_mapping,
                ),
                metadata={"stage_02_processing_hints": sentence["processing_hints"]}
                if "processing_hints" in sentence
                else None,
                **layers,
            )
        )
    return requests, [item for index, item in enumerate(annotations or []) if index not in assigned]
