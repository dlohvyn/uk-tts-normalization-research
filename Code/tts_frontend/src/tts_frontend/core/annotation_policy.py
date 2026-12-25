"""Resolve caller-supplied annotations before running the selected processors."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field, fields
from itertools import pairwise
from types import MappingProxyType
from typing import Any, Literal

import regex

from .annotations import Annotation, Layer, annotation_snapshot_id, validate_layer
from .languages import language_tag

_METADATA_FIELDS = {item.name for item in fields(Annotation)} | {
    "coordinate_system",
    "snapshot_text",
    "text",
}


@dataclass(frozen=True, slots=True)
class AnnotationRule:
    action: Literal["honor", "ignore", "override"]
    payload: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.action not in ("honor", "ignore", "override"):
            raise ValueError("Unknown annotation action.")
        if self.action == "override":
            object.__setattr__(self, "payload", MappingProxyType(_payload(self.payload)))
        elif self.payload is not None:
            raise ValueError("Only override rules accept a payload.")


@dataclass(frozen=True, slots=True)
class AnnotationPolicy:
    """Reusable rules and retention policy for annotations supplied to Pipeline."""

    by_id: Mapping[str, AnnotationRule] = field(default_factory=dict)
    by_kind: Mapping[str, AnnotationRule] = field(default_factory=dict)
    preserve: Literal["required", "all"] = "required"
    on_unmapped_required: Literal["strict", "passthrough"] | None = None

    def __post_init__(self) -> None:
        if self.preserve not in ("required", "all"):
            raise ValueError("Unknown annotation preservation policy.")
        if self.on_unmapped_required not in (None, "strict", "passthrough"):
            raise ValueError("Unknown unmapped annotation policy.")
        for name in ("by_id", "by_kind"):
            value = getattr(self, name)
            if not isinstance(value, Mapping) or any(
                not isinstance(key, str) or not key.strip() or not isinstance(rule, AnnotationRule)
                for key, rule in value.items()
            ):
                raise TypeError(f"{name} requires nonempty keys and AnnotationRule values.")
            object.__setattr__(self, name, MappingProxyType(dict(value)))


class AnnotationCompatibilityError(ValueError):
    """A required annotation cannot be kept on a verified text snapshot."""


def _payload(value: object) -> dict[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise TypeError("Annotation payload must be a mapping with string keys.")
    if _METADATA_FIELDS.intersection(value):
        raise ValueError("Annotation payload cannot change annotation identity or coordinates.")
    return deepcopy(dict(value))


def _validate_kind(item: dict[str, Any], *, typed: bool) -> None:
    kind = item["kind"]
    point = item["start"] == item["end"]
    if point and kind in {"language", "protected", "block", "pronunciation"}:
        raise ValueError(f"{kind} requires a nonempty annotation interval.")
    for key in ("vowel_offset", "mark_offset"):
        if key in item and (
            type(item[key]) is not int or not item["start"] <= item[key] < item["end"]
        ):
            raise ValueError(f"Annotation {key} must be inside the range.")
    if kind == "language":
        item["language"] = language_tag(item.get("language"))
    elif typed and kind == "pause":
        duration = item.get("duration_ms")
        if not point or (duration is not None and (type(duration) is not int or duration < 0)):
            raise ValueError("A pause requires a point and an optional nonnegative duration_ms.")
    elif typed and kind == "pronunciation":
        for key in ("value", "alphabet"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f"A pronunciation requires a nonempty {key}.")
    elif kind == "block" and not isinstance(item.get("block_type", "paragraph"), str):
        raise ValueError("A block annotation requires a string block_type.")


def _resolve_languages(records: Layer, text: str) -> Layer:
    """Present disjoint language spans to stages with different routing capabilities."""
    ranges = sorted(
        (item for item in records if item["kind"] == "language"), key=lambda item: item["start"]
    )
    if not ranges:
        return records

    points = sorted({item[key] for item in ranges for key in ("start", "end")})
    active = []
    resolved = []
    index = 0
    for start, end in pairwise(points):
        active = [item for item in active if item["end"] > start]
        while index < len(ranges) and ranges[index]["start"] == start:
            active.append(ranges[index])
            index += 1
        if not active:
            continue
        explicit = [item for item in active if item.get("source") != "tool"]
        candidates = explicit or active
        item = min(candidates, key=lambda candidate: candidate["end"] - candidate["start"])
        if any(
            other["language"] != item["language"]
            and (
                not other["start"] <= item["start"] <= item["end"] <= other["end"]
                or (other["start"], other["end"]) == (item["start"], item["end"])
            )
            for other in candidates
        ):
            raise ValueError(f"Conflicting language annotations at [{start}, {end}).")
        if resolved and resolved[-1]["id"] == item["id"] and resolved[-1]["end"] == start:
            start = resolved.pop()["start"]
        record = {**item, "start": start, "end": end}
        for key in ("surface", "text"):
            if key in record:
                record[key] = text[start:end]
        resolved.append(record)
    return [item for item in records if item["kind"] != "language"] + resolved


def _explicit_id(entry: object) -> object:
    if isinstance(entry, Annotation):
        return entry.id
    return entry.get("id") if isinstance(entry, dict) else None


def prepare_annotations(
    text: str,
    supplied: Sequence[Annotation | dict[str, Any]],
    policy: AnnotationPolicy,
) -> tuple[Layer, dict[str, Any]]:
    if not isinstance(supplied, Sequence) or isinstance(supplied, (str, bytes)):
        raise TypeError("annotations must be a sequence of records.")
    if not isinstance(text, str):
        raise TypeError("Annotated input must be text.")
    snapshot = annotation_snapshot_id(text)
    explicit_ids = {value for entry in supplied if isinstance(value := _explicit_id(entry), str)}
    boundaries = {0, *(match.end() for match in regex.finditer(r"\X", text))}
    originals, records, decisions = [], [], []
    ids = set()
    for position, entry in enumerate(supplied, start=1):
        typed = isinstance(entry, Annotation)
        if typed:
            original = {item.name: getattr(entry, item.name) for item in fields(Annotation)}
            original["payload"] = _payload(entry.payload)
            if original["surface"] is None:
                del original["surface"]
            if type(entry.required) is not bool:
                raise TypeError("Annotation.required must be a boolean.")
        elif isinstance(entry, dict):
            original = deepcopy(entry)
        else:
            raise TypeError("Each annotation must be an Annotation or a dictionary.")
        if (
            original.get("snapshot_id", snapshot) != snapshot
            or original.get("snapshot_text", text) != text
        ):
            raise ValueError("Annotation belongs to a different text snapshot.")
        if original.get("coordinate_system", "document_text") != "document_text":
            raise ValueError("Input annotations must use document_text coordinates.")
        record = deepcopy(
            {
                key: value
                for key, value in original.items()
                if key not in {"snapshot_id", "snapshot_text"}
            }
        )
        if typed:
            record.update(record.pop("payload"))
        kind = record.get("kind")
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError("An annotation requires a nonempty kind.")
        if "id" not in record:
            generated = f"legacy-{position}"
            while generated in explicit_ids:
                generated += "-"
            record["id"] = generated
        annotation_id = record["id"]
        if not isinstance(annotation_id, str) or not annotation_id.strip() or annotation_id in ids:
            raise ValueError(f"Invalid or duplicate annotation ID: {annotation_id!r}.")
        ids.add(annotation_id)
        if typed and (not isinstance(entry.source, str) or not entry.source.strip()):
            raise ValueError("Annotation.source must be a nonempty string.")
        validate_layer(text, "annotations", [record])
        if record["start"] not in boundaries or record["end"] not in boundaries:
            raise ValueError("An annotation cannot split a grapheme cluster.")
        _validate_kind(record, typed=typed)

        rule = policy.by_id.get(annotation_id)
        reason = "id" if rule is not None else "kind" if kind in policy.by_kind else "default"
        rule = rule if rule is not None else policy.by_kind.get(kind)
        action = rule.action if rule is not None else "honor"
        originals.append({**original, "id": annotation_id, "snapshot_id": snapshot})
        decisions.append({"id": annotation_id, "action": action, "reason": reason})
        if action == "ignore":
            continue
        if action == "override":
            if typed:
                for key in original["payload"]:
                    del record[key]
            else:
                # Legacy dictionaries mix extension fields and payload at the top level.
                record = {key: value for key, value in record.items() if key in _METADATA_FIELDS}
            record.update(_payload(rule.payload))
            _validate_kind(record, typed=True)
            validate_layer(text, "annotations", [record])
        if policy.preserve == "all":
            record["required"] = True
        records.append(record)

    effective = _resolve_languages(records, text)
    ranges_by_id: dict[str, list[list[int]]] = {}
    for item in effective:
        ranges_by_id.setdefault(item["id"], []).append([item["start"], item["end"]])
    for decision in decisions:
        decision["active_ranges"] = ranges_by_id.get(decision["id"], [])
    return effective, {
        "snapshot_id": snapshot,
        "annotations": originals,
        "decisions": decisions,
        "on_unmapped_required": policy.on_unmapped_required,
    }
