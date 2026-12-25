"""Parse explicit user annotations at the pipeline input boundary."""

import json
from typing import Any, Never

from .core.annotations import Annotation, annotation_snapshot_id
from .core.languages import language_tag
from .core.models import TextDocument

_PAYLOAD_KEYS = {
    "language": {"language"},
    "pause": {"duration_ms"},
    "pronunciation": {"value", "alphabet", "language", "profile"},
    "protected": set(),
    "block": {"block_type"},
    "no_process": set(),
    "non_speech": {"label"},
}
_POINT_KINDS = {"pause", "non_speech"}


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f"Duplicate JSON field: {key!r}.")
        record[key] = value
    return record


def _reject_constant(value: str) -> Never:
    raise ValueError(f"Invalid JSON constant: {value}.")


def _fields(record: object, name: str, required: set[str], optional: set[str]) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise TypeError(f"{name} must be a JSON object.")
    missing = required - record.keys()
    unknown = record.keys() - required - optional
    if missing or unknown:
        raise ValueError(
            f"Invalid {name} fields. Missing: {sorted(missing)}. Unknown: {sorted(unknown)}."
        )
    return record


def _annotation(record: object, snapshot_id: str, index: int) -> Annotation:
    name = f"annotations[{index}]"
    item = _fields(record, name, {"id", "kind", "start", "end", "required", "payload"}, {"surface"})
    kind = item["kind"]
    if not isinstance(kind, str) or kind not in _PAYLOAD_KEYS:
        raise ValueError(f"{name}.kind is unsupported: {kind!r}.")
    payload = _fields(item["payload"], f"{name}.payload", set(), _PAYLOAD_KEYS[kind])
    for key, value in payload.items():
        if key == "duration_ms":
            if type(value) is not int or value < 0:
                raise ValueError(f"{name}.payload.duration_ms must be a nonnegative integer.")
        elif not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name}.payload.{key} must be a nonempty string.")
    if "surface" in item and not isinstance(item["surface"], str):
        raise ValueError(f"{name}.surface must be a string.")
    if (item["start"] == item["end"]) != (kind in _POINT_KINDS):
        raise ValueError(
            f"{name} must be a point for {kind!r}."
            if kind in _POINT_KINDS
            else f"{name} must be a nonempty range for {kind!r}."
        )
    return Annotation(snapshot_id=snapshot_id, **item)


def parse_annotated_text(source: str) -> tuple[TextDocument, list[Annotation]]:
    """Decode the versioned annotated-text format into the existing document contract."""
    if not isinstance(source, str):
        raise TypeError("process_json expects a JSON string.")
    data = _fields(
        json.loads(source, object_pairs_hook=_unique_object, parse_constant=_reject_constant),
        "request",
        {"schema_version", "format", "document_id", "text", "annotations"},
        {"language", "snapshot_id"},
    )
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("Unsupported schema_version. Expected 1.")
    if data["format"] != "annotated_text":
        raise ValueError("Unsupported format. Expected 'annotated_text'.")
    if not isinstance(data["document_id"], str) or not data["document_id"].strip():
        raise ValueError("document_id must be a nonempty string.")
    text = data["text"]
    if not isinstance(text, str):
        raise TypeError("text must be a string.")
    language = data.get("language")
    if language is not None:
        language_tag(language)
    snapshot_id = annotation_snapshot_id(text)
    if data.get("snapshot_id", snapshot_id) != snapshot_id:
        raise ValueError("snapshot_id does not match the supplied text.")
    if not isinstance(data["annotations"], list):
        raise TypeError("annotations must be a JSON array.")

    annotations = [
        _annotation(item, snapshot_id, index) for index, item in enumerate(data["annotations"])
    ]
    document = TextDocument.from_text(text, language=language)
    document.metadata["document_id"] = data["document_id"]
    return document, annotations
