"""Projection through range mappings between text snapshots."""

from typing import Any


def identity_mapping(text: str, source: str) -> dict[str, Any]:
    """Map unchanged code-point positions into the named input snapshot."""
    return {
        "source": source,
        "unit": "unicode_code_points",
        "segments": [
            {"output_range": [0, len(text)], "source_range": [0, len(text)], "mode": "linear"}
        ]
        if text
        else [],
    }


def link_normalization_mapping(local: dict[str, Any], original: dict[str, Any]) -> dict[str, Any]:
    """Keep both legs so a source gap cannot turn into a contiguous range."""
    return {
        "source": "original_text",
        "unit": "unicode_code_points",
        "chain": [local, original],
    }


def project_source_ranges(mapping: dict[str, Any], start: int, end: int) -> list[tuple[int, int]]:
    """Project a nonempty output span without guessing inside a non-linear segment.

    Return ordered, disjoint source ranges. Gaps may correspond to deleted input.
    """
    if "chain" in mapping:
        local, original = mapping["chain"]
        ranges = []
        for left, right in project_source_ranges(local, start, end):
            if left < right:
                ranges.extend(project_source_ranges(original, left, right))
            else:
                anchor = _project_boundary(original, left)
                if anchor is not None:
                    ranges.append((anchor, anchor))
        return _merge(ranges)

    segments = mapping["segments"]
    output_length = segments[-1]["output_range"][1] if segments else 0
    if not 0 <= start < end <= output_length:
        raise ValueError("Output span is outside the mapped text or empty.")
    ranges = []
    for segment in segments:
        left, right = segment["output_range"]
        if right <= start:
            continue
        if left >= end:
            break
        source_start, source_end = segment["source_range"]
        if segment["mode"] == "linear":
            ranges.append((source_start + max(start - left, 0), source_end - max(right - end, 0)))
        else:
            ranges.append((source_start, source_end))

    return _merge(ranges)


def _merge(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for left, right in sorted(ranges):
        if merged and merged[-1][1] >= left:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return merged


def _project_boundary(mapping: dict[str, Any], point: int) -> int | None:
    if "chain" in mapping:
        local, original = mapping["chain"]
        point = _project_boundary(local, point)
        return None if point is None else _project_boundary(original, point)
    candidates = set()
    for segment in mapping["segments"]:
        start, end = segment["output_range"]
        left, right = segment["source_range"]
        if point == start:
            candidates.add(left)
        if point == end:
            candidates.add(right)
        if start < point < end and segment["mode"] == "linear":
            candidates.add(left + point - start)
    return candidates.pop() if len(candidates) == 1 else None


def project_output_range(mapping: dict[str, Any], start: int, end: int) -> tuple[int, int] | None:
    """Project input boundaries through a single verified mapping when both are unique."""
    reversed_mapping = {
        "segments": [
            {
                "output_range": segment["source_range"],
                "source_range": segment["output_range"],
                "mode": segment["mode"],
            }
            for segment in mapping["segments"]
        ]
    }
    left = _project_boundary(reversed_mapping, start)
    right = _project_boundary(reversed_mapping, end)
    if left is None or right is None or (start < end and left >= right):
        return None
    return left, right


def _output_length(mapping: dict[str, Any]) -> int:
    if "chain" in mapping:
        return _output_length(mapping["chain"][0])
    segments = mapping["segments"]
    return segments[-1]["output_range"][1] if segments else 0


def validate_offset_mapping(
    mapping: Any,
    output_length: int,
    source_length: int,
    *,
    source: str = "original_text",
    allow_insertions: bool = False,
) -> None:
    """Require complete output coverage and valid linear or range segments."""
    try:
        if mapping["unit"] != "unicode_code_points" or mapping["source"] != source:
            raise ValueError
        if "chain" in mapping:
            if source != "original_text":
                raise ValueError
            local, original = mapping["chain"]
            intermediate_length = _output_length(original)
            validate_offset_mapping(
                local,
                output_length,
                intermediate_length,
                source="normalization_input",
                allow_insertions=True,
            )
            validate_offset_mapping(original, intermediate_length, source_length)
            return
        cursor = 0
        for segment in mapping["segments"]:
            start, end = segment["output_range"]
            left, right = segment["source_range"]
            if any(type(offset) is not int for offset in (start, end, left, right)):
                raise ValueError
            if not (cursor == start < end <= output_length and 0 <= left <= right <= source_length):
                raise ValueError
            if left == right and not allow_insertions:
                raise ValueError
            if segment["mode"] not in {"linear", "range"} or (
                segment["mode"] == "linear" and end - start != right - left
            ):
                raise ValueError
            cursor = end
        if cursor != output_length:
            raise ValueError
    except (IndexError, KeyError, TypeError, ValueError) as error:
        stage = "Stage 01 " if source == "original_text" else ""
        raise ValueError(f"Invalid {stage}offset mapping.") from error
