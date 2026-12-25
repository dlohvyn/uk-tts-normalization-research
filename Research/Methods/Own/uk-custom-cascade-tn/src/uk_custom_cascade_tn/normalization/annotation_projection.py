"""Exact projection for engines that provide a complete, lossless local mapping."""

from bisect import bisect_right
from dataclasses import dataclass, field
from typing import Any

import regex

from ..core.annotations import annotation_snapshot_id
from ..core.offsets import project_output_range, validate_offset_mapping
from .contracts import NormalizationCompatibilityError

EXACT_ANNOTATION_PROJECTION = "exact_annotation_projection"
_PAYLOAD_OFFSETS = ("vowel_offset", "mark_offset")
_SPAN_KINDS = frozenset({"block", "language"})


def validate_exact_mapping(mapping: dict, source: str, output: str) -> None:
    """Prove that segments cover both snapshots and linear slices are unchanged."""
    validate_offset_mapping(mapping, len(output), len(source), source="normalization_input")
    cursor = 0
    for segment in mapping["segments"]:
        left, right = segment["source_range"]
        start, end = segment["output_range"]
        if left != cursor:
            raise ValueError("Mapping must cover the source in order.")
        if segment["mode"] == "linear" and source[left:right] != output[start:end]:
            raise ValueError("A linear segment changed the source.")
        cursor = right
    if cursor != len(source):
        raise ValueError("Mapping does not cover the full source.")


def grapheme_boundaries(text: str) -> frozenset[int]:
    return frozenset({0, *(match.end() for match in regex.finditer(r"\X", text))})


@dataclass(slots=True)
class ExactAnnotationProjection:
    source: str
    output: str
    mapping: dict
    _rewrites: tuple[tuple[int, int], ...] = field(init=False)
    _ends: tuple[int, ...] = field(init=False)
    _source_id: str = field(init=False)
    _output_id: str = field(init=False)
    _source_edges: frozenset[int] = field(init=False)
    _output_edges: frozenset[int] = field(init=False)

    def __post_init__(self) -> None:
        self._rewrites = tuple(
            tuple(segment["source_range"])
            for segment in self.mapping["segments"]
            if segment["mode"] == "range"
        )
        self._ends = tuple(end for _, end in self._rewrites)
        self._source_id = annotation_snapshot_id(self.source)
        self._source_edges = grapheme_boundaries(self.source)
        if self.source == self.output:
            self._output_id, self._output_edges = self._source_id, self._source_edges
        else:
            self._output_id = annotation_snapshot_id(self.output)
            self._output_edges = grapheme_boundaries(self.output)

    def _touches_rewrite(self, start: int, end: int) -> bool:
        index = bisect_right(self._ends, start)
        return start < end and index < len(self._rewrites) and self._rewrites[index][0] < end

    def project(
        self, item: dict[str, Any], *, annotation: bool
    ) -> tuple[dict[str, Any] | None, str | None]:
        start, end = item["start"], item["end"]
        if (
            item.get("snapshot_id", self._source_id) != self._source_id
            or item.get("snapshot_text", self.source) != self.source
            or item.get("coordinate_system", "normalization_input") != "normalization_input"
        ):
            raise NormalizationCompatibilityError(
                "TN_SNAPSHOT_MISMATCH", "An input layer does not belong to the TN snapshot."
            )
        if annotation and (start not in self._source_edges or end not in self._source_edges):
            raise NormalizationCompatibilityError(
                "INVALID_TN_ANNOTATION", "An input annotation splits a grapheme cluster."
            )
        for key in _PAYLOAD_OFFSETS:
            if key in item and (type(item[key]) is not int or not start <= item[key] < end):
                raise NormalizationCompatibilityError(
                    "INVALID_TN_ANNOTATION", f"Input {key} is outside the annotated range."
                )

        bounds = project_output_range(self.mapping, start, end) if self.source else (0, 0)
        if bounds is None:
            return None, "ambiguous boundaries"
        a, b = bounds
        if annotation and (a not in self._output_edges or b not in self._output_edges):
            return None, "output boundary splits a grapheme cluster"
        if annotation and item.get("kind") not in _SPAN_KINDS and self._touches_rewrite(start, end):
            return None, "annotation is bound to rewritten source text"

        remapped = {**item, "start": a, "end": b}
        for key in _PAYLOAD_OFFSETS:
            if key in item:
                position = item[key]
                if self._touches_rewrite(position, position + 1):
                    return None, f"{key} refers to rewritten text"
                projected = project_output_range(self.mapping, position, position + 1)
                if projected is None or not a <= projected[0] < projected[1] <= b:
                    return None, f"{key} has no exact projection"
                remapped[key] = projected[0]
        for key in ("text", "surface"):
            if key in item:
                remapped[key] = self.output[a:b]
        if "snapshot_id" in item:
            remapped["snapshot_id"] = self._output_id
        if "snapshot_text" in item:
            remapped["snapshot_text"] = self.output
        if "coordinate_system" in item:
            remapped["coordinate_system"] = "normalized_text"
        return remapped, None
