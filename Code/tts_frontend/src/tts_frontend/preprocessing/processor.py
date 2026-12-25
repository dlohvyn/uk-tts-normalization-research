"""P0 Plain Text input preprocessing stage."""

from dataclasses import replace
from typing import Any

from ..core import TextDocument
from ..core.annotation_policy import AnnotationCompatibilityError
from ..core.offsets import identity_mapping, project_output_range
from .config import PreprocessingConfig
from .mapping import _MappedCharacter, _offset_mapping
from .operations import (
    normalize_horizontal_whitespace,
    normalize_line_endings,
    normalize_nfc,
    remove_leading_bom,
    remove_technical_noise,
)

_METADATA_KEY = "input_preprocessing"


class InputPreprocessor:
    """Preprocess Plain Text without linguistic analysis or normalization."""

    def __init__(self, config: PreprocessingConfig | None = None) -> None:
        self.config = config if config is not None else PreprocessingConfig()

    def process(self, document: TextDocument) -> TextDocument:
        """Return a preprocessed document with diagnostics and source offsets."""
        if not isinstance(document, TextDocument):
            raise TypeError("InputPreprocessor.process expects a TextDocument.")
        if not isinstance(document.original_text, str) or not isinstance(document.text, str):
            raise TypeError("TextDocument.original_text and text must be strings.")
        if not isinstance(document.metadata, dict):
            raise TypeError("TextDocument.metadata must be a dictionary.")
        if self.config.source_format != "plain_text":
            raise ValueError("Stage 01 currently supports only source_format='plain_text'.")

        previous = document.metadata.get(_METADATA_KEY)
        if self._is_already_processed(previous, document):
            return document
        if document.text != document.original_text:
            raise ValueError(
                "InputPreprocessor must run before text-changing processors unless a prior "
                "Stage 01 mapping is available."
            )

        source_text = document.original_text
        characters = [
            _MappedCharacter(value, index, index + 1) for index, value in enumerate(document.text)
        ]
        transformations: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        characters = normalize_line_endings(characters, source_text, transformations)
        characters = remove_technical_noise(characters, source_text, transformations, warnings)
        characters = normalize_nfc(characters, source_text, transformations)
        characters = normalize_horizontal_whitespace(characters, source_text, transformations)

        # Trimming can expose a BOM that was not at the document start before whitespace cleanup.
        while characters and characters[0].value == "\ufeff":
            characters = remove_leading_bom(characters, source_text, transformations)
            characters = normalize_horizontal_whitespace(characters, source_text, transformations)
            characters = normalize_nfc(characters, source_text, transformations)

        text = "".join(character.value for character in characters)
        preprocessing_metadata: dict[str, Any] = {
            "source_format": self.config.source_format,
            "original_text": source_text,
            "preprocessed_text": text,
            "offset_mapping": _offset_mapping(characters),
            "transformations": transformations,
            "warnings": warnings,
        }
        metadata = dict(document.metadata)
        if "annotation_input" in metadata and "annotations" in metadata:
            annotations = metadata.pop("annotations")
            if text != source_text:
                annotations, unmapped = _map_annotations(
                    annotations, text, preprocessing_metadata["offset_mapping"]
                )
                required = [
                    item["id"] for item in unmapped if item.get("required", item["kind"] != "block")
                ]
                if required:
                    if metadata["annotation_input"]["on_unmapped_required"] != "passthrough":
                        raise AnnotationCompatibilityError(
                            f"Preprocessing cannot preserve required annotations: {', '.join(required)}."
                        )
                    text = source_text
                    annotations = document.metadata["annotations"]
                    preprocessing_metadata.update(
                        preprocessed_text=text,
                        offset_mapping=identity_mapping(text, "original_text"),
                        transformations=[],
                        warnings=[{"code": "ANNOTATIONS_PASSTHROUGH", "annotation_ids": required}],
                        status="skipped",
                    )
                else:
                    warnings.extend(
                        {"code": "ANNOTATION_NOT_REMAPPED", "annotation_id": item["id"]}
                        for item in unmapped
                    )
            preprocessing_metadata["annotations"] = [
                {**item, "coordinate_system": "preprocessed_text"} for item in annotations
            ]
        metadata[_METADATA_KEY] = preprocessing_metadata
        return replace(document, text=text, metadata=metadata)

    @staticmethod
    def _is_already_processed(previous: Any, document: TextDocument) -> bool:
        return (
            isinstance(previous, dict)
            and previous.get("source_format") == "plain_text"
            and previous.get("original_text") == document.original_text
            and previous.get("preprocessed_text") == document.text
            and isinstance(previous.get("offset_mapping"), dict)
        )


def _map_annotations(annotations, text, mapping):
    projected, unmapped = [], []
    for item in annotations:
        bounds = project_output_range(mapping, item["start"], item["end"])
        offsets = {
            key: project_output_range(mapping, item[key], item[key] + 1)
            for key in ("vowel_offset", "mark_offset")
            if key in item
        }
        if bounds is None or any(
            offset is None or offset[1] != offset[0] + 1 or not bounds[0] <= offset[0] < bounds[1]
            for offset in offsets.values()
        ):
            unmapped.append(item)
            continue
        start, end = bounds
        record = {**item, "start": start, "end": end}
        for key, offset in offsets.items():
            record[key] = offset[0]
        for key in ("surface", "text"):
            if key in item:
                record[key] = text[start:end]
        projected.append(record)
    return projected, unmapped
