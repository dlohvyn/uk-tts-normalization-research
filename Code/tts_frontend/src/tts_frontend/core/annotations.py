"""Shared text layers and provenance conventions for frontend tools."""

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from .languages import language_tag

type Layer = list[dict[str, Any]]


def annotation_snapshot_id(text: str) -> str:
    """Identify the exact text that owns the annotation offsets."""
    return sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()


@dataclass(frozen=True, slots=True)
class Annotation:
    """User annotation with offsets on one text snapshot."""

    id: str
    kind: str
    start: int
    end: int
    snapshot_id: str
    payload: Mapping[str, Any]
    required: bool
    source: str = "request"
    surface: str | None = None


@dataclass(frozen=True, slots=True)
class SourceReference:
    document_id: str | None = None
    segment_id: str | int | None = None
    document_start: int = 0
    coordinate_system: str = "document_text"
    offset_mapping: dict[str, Any] | None = None
    snapshot_text: str | None = None


@dataclass(frozen=True, slots=True)
class ProcessingWarning:
    code: str
    message: str
    input_range: tuple[int, int] | None = None


def validate_layer(text: str, name: str, layer: Layer | None) -> None:
    if layer is None:
        return
    if not isinstance(layer, list):
        raise TypeError(f"{name} must be a list or None.")
    intervals = []
    for record in layer:
        if not isinstance(record, dict):
            raise TypeError(f"{name} records must be dictionaries.")
        start, end = record.get("start"), record.get("end")
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start <= end <= len(text)
            or (start == end and name not in {"annotations", "transformations"})
        ):
            raise ValueError(f"Invalid local range in {name}: [{start}, {end}).")
        for key in ("text", "surface"):
            if key in record and record[key] != text[start:end]:
                raise ValueError(f"{name}.{key} does not match the text at [{start}, {end}).")
        for key in (
            "language",
            "detected_language",
            "context_language",
            "normalization_language",
            "pronunciation_language",
        ):
            if key in record and record[key] is not None:
                language_tag(record[key])
        if name == "language_spans" and not isinstance(record.get("detected_language"), str):
            raise ValueError("A language span requires a detected_language tag.")
        if name == "annotations" and "required" in record and type(record["required"]) is not bool:
            raise TypeError("annotations.required must be a boolean.")
        intervals.append((start, end))
    if name == "language_spans":
        cursor = 0
        for start, end in sorted(intervals):
            if start < cursor:
                raise ValueError("Primary language spans must not overlap.")
            cursor = end
