"""Bind immutable Stage 03 inputs to one Custom TN invocation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from uuid import uuid4

from ....core.annotations import Layer, annotation_snapshot_id
from ....core.languages import language_tag
from ...contracts import NormalizationCompatibilityError, NormalizationInput
from ...protection import explicit_protection
from ...span_detection._immutable import freeze_attributes
from ...span_detection.atomic import DetectionInputValidator
from ...span_detection.contracts import DetectionInput, Interval, ReadOnlyAttributes
from ...validation import validate_input

type FrozenLayer = tuple[ReadOnlyAttributes, ...]


@dataclass(frozen=True, slots=True)
class SnapshotRef:
    request_id: str
    snapshot_id: str

    def require(self, other: SnapshotRef) -> None:
        if self != other:
            raise NormalizationCompatibilityError(
                "TN_SNAPSHOT_MISMATCH", "The reference belongs to a different TN request."
            )


def _validate_layer_snapshot(item: Mapping, text: str, snapshot_id: str) -> None:
    if (
        item.get("coordinate_system", "normalization_input") != "normalization_input"
        or item.get("snapshot_id", snapshot_id) != snapshot_id
        or item.get("snapshot_text", text) != text
    ):
        raise NormalizationCompatibilityError(
            "TN_SNAPSHOT_MISMATCH", "A positioned record does not belong to the TN input."
        )


def _bind_layer(layer: Layer | None, text: str, snapshot_id: str) -> FrozenLayer | None:
    if layer is None:
        return None
    for item in layer:
        _validate_layer_snapshot(item, text, snapshot_id)
    return tuple(freeze_attributes(item) for item in layer)


@dataclass(frozen=True, slots=True)
class TNExecutionContext:
    snapshot: SnapshotRef
    text: str
    context_language: str | None
    annotations: FrozenLayer | None
    language_spans: FrozenLayer | None
    tokens: FrozenLayer | None
    protection_records: FrozenLayer | None
    protected_ranges: tuple[Interval, ...]
    left_context: str | None
    right_context: str | None
    source: ReadOnlyAttributes | None
    metadata: ReadOnlyAttributes | None

    def supports_ukrainian_span(self, start: int, end: int) -> bool:
        neutral = {"und", "mul", "zxx"}
        specific = {
            language_tag(span["detected_language"]).split("-")[0]
            for span in self.language_spans or ()
            if span["start"] < end and start < span["end"]
        } - neutral
        if specific:
            return specific == {"uk"}
        return self.context_language is None or language_tag(self.context_language).split("-")[
            0
        ] in (neutral | {"uk"})

    @classmethod
    def from_input(cls, data: NormalizationInput) -> TNExecutionContext:
        validate_input(data)
        text = data.text
        source = data.source
        if source is not None and source.snapshot_text is not None:
            source_text = source.snapshot_text
            if not isinstance(source_text, str):
                raise TypeError("source.snapshot_text must be a string or None.")
            if source.coordinate_system != "normalization_input" and (
                source.segment_id is not None or source.document_start != 0
            ):
                start = source.document_start
                if start + len(text) > len(source_text):
                    raise NormalizationCompatibilityError(
                        "TN_SNAPSHOT_MISMATCH", "The TN input is outside its parent snapshot."
                    )
                source_text = source_text[start : start + len(text)]
            if source_text != text:
                raise NormalizationCompatibilityError(
                    "TN_SNAPSHOT_MISMATCH", "The TN input differs from its source snapshot."
                )

        snapshot = SnapshotRef(uuid4().hex, annotation_snapshot_id(text))
        annotations = _bind_layer(data.annotations, text, snapshot.snapshot_id)
        language_spans = _bind_layer(data.language_spans, text, snapshot.snapshot_id)
        tokens = _bind_layer(data.tokens, text, snapshot.snapshot_id)
        protection = _bind_layer(data.protected_ranges, text, snapshot.snapshot_id)
        mask = explicit_protection(text, annotations, protection)
        mask = DetectionInputValidator().validate(DetectionInput(text, protected_ranges=mask))
        return cls(
            snapshot,
            text,
            data.context_language,
            annotations,
            language_spans,
            tokens,
            protection,
            mask.protected_ranges,
            data.left_context,
            data.right_context,
            freeze_attributes(asdict(source)) if source is not None else None,
            freeze_attributes(data.metadata) if data.metadata is not None else None,
        )
