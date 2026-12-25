"""Validate annotation provenance, stress coordinates and engine output."""

from dataclasses import replace
from itertools import pairwise

import regex

from ..core.annotations import ProcessingWarning, SourceReference, validate_layer
from ..core.languages import language_tag
from .contracts import ACUTE, G2PEngine, PhonemizationInput, PhonemizationResult, PhoneticUnit

WORD = regex.compile(r"[\p{L}\p{M}\p{N}]+(?:[-‐‑/'’ʼ_][\p{L}\p{M}\p{N}]+)*")
VOWELS = regex.compile(r"(?i)[aeiouyаеєиіїоуюяыэёɐäöüąęó]")
LETTER = regex.compile(r"\p{L}")
_NON_IPA = regex.compile(r"(?V1)[\p{L}--[\p{Latin}\p{Lm}βθχ]]")
_GRAPHEME = regex.compile(r"\X")
_LAYERS = ("language_spans", "annotations", "stress_annotations", "protected_ranges", "sentences")
_ALIGNMENT_LEVELS = {"unknown": 0, "chunk": 1, "word": 2, "phone": 3}


def validate_result(
    request: PhonemizationInput, engine: G2PEngine, result: PhonemizationResult
) -> None:
    if (
        not isinstance(result, PhonemizationResult)
        or result.original_text != request.text
        or result.engine_id != engine.engine_id
        or result.status not in {"success", "partial", "skipped", "failed"}
        or not isinstance(result.units, list)
        or not isinstance(result.warnings, list)
        or (result.status == "partial" and not result.warnings)
        or any(
            value is not None and not isinstance(value, dict)
            for value in (result.metadata, result.diagnostics)
        )
        or any(not isinstance(unit, PhoneticUnit) for unit in result.units)
        or any(not isinstance(warning, ProcessingWarning) for warning in result.warnings)
    ):
        raise ValueError("Invalid engine result or mismatched request.")
    for warning in result.warnings:
        if warning.input_range is not None:
            start, end = warning.input_range
            if (
                type(start) is not int
                or type(end) is not int
                or not 0 <= start <= end <= len(request.text)
            ):
                raise ValueError("Engine warning range must use local code-point offsets.")
    if result.status == "failed":
        if result.units:
            raise ValueError("A failed engine result must have no units.")
        return
    text = request.text
    capabilities = engine.capabilities
    alphabet = capabilities.output_alphabet
    graphemes = grapheme_boundaries(text)
    cursor = 0
    for unit in result.units:
        start, end = unit.source_start, unit.source_end
        if (
            type(start) is not int
            or type(end) is not int
            or not cursor <= start <= end <= len(text)
            or start not in graphemes
            or end not in graphemes
            or unit.engine_id != engine.engine_id
            or unit.alignment_level not in _ALIGNMENT_LEVELS
            or (start > cursor and text[cursor:start].strip())
            or not isinstance(unit.value, str)
            or (unit.metadata is not None and not isinstance(unit.metadata, dict))
        ):
            raise ValueError("Invalid source alignment or engine provenance.")
        if unit.unit_type == "PHONEMES":
            if (
                result.status == "skipped"
                or start == end
                or unit.alphabet != alphabet
                or not alphabet
                or unit.language != request.context_language
                or not unit.language
                or not LETTER.search(unit.value)
                or _ALIGNMENT_LEVELS[unit.alignment_level]
                > _ALIGNMENT_LEVELS.get(capabilities.alignment_level, 0)
                or (alphabet == "ipa" and _NON_IPA.search(unit.value))
                or (unit.metadata or {}).get("profile") != capabilities.transcription_profile
            ):
                raise ValueError("Invalid phoneme value, language, alphabet or profile.")
        elif unit.unit_type in {"RAW_TEXT", "PUNCTUATION"}:
            if unit.value != text[start:end] or unit.alphabet is not None or start == end:
                raise ValueError("Invalid literal unit.")
            if unit.unit_type == "PUNCTUATION" and not regex.fullmatch(r"\p{P}+", unit.value):
                raise ValueError("Punctuation units can contain punctuation only.")
            if unit.unit_type == "RAW_TEXT" and result.status == "success" and unit.value.strip():
                raise ValueError("Raw text cannot be reported as successful phonemization.")
        elif unit.unit_type not in {"WORD_BOUNDARY", "SENTENCE_BOUNDARY", "PAUSE", "NON_SPEECH"}:
            raise ValueError("Invalid phonetic unit type.")
        elif start != end or unit.alphabet is not None:
            raise ValueError("Engine boundary/event units must have a point and no alphabet.")
        cursor = end
    if text[cursor:].strip() or (
        result.status == "success"
        and LETTER.search(text)
        and not any(unit.unit_type == "PHONEMES" for unit in result.units)
    ):
        raise ValueError("Engine left significant source text uncovered.")


def grapheme_boundaries(text: str) -> set[int]:
    return {0, *(match.end() for match in _GRAPHEME.finditer(text))}


def required(item: dict) -> bool:
    return item.get("required", item.get("kind") not in {"block", "structure", "protected"})


def validate_input(
    data: PhonemizationInput, strict: bool
) -> tuple[PhonemizationInput, list[ProcessingWarning], bool]:
    if not isinstance(data, PhonemizationInput) or not isinstance(data.text, str):
        raise TypeError("Expected a PhonemizationInput with text: str.")
    if data.context_language is not None:
        language_tag(data.context_language)
    if any(
        value is not None and not isinstance(value, str)
        for value in (data.left_context, data.right_context)
    ):
        raise TypeError("Left and right context must be strings.")
    if data.metadata is not None and not isinstance(data.metadata, dict):
        raise TypeError("metadata must be a dictionary.")
    source = data.source
    if source is not None and (
        not isinstance(source, SourceReference)
        or type(source.document_start) is not int
        or source.document_start < 0
    ):
        raise ValueError("Invalid source reference.")
    stale_source = source is not None and source.snapshot_text not in (None, data.text)
    coordinates = source.coordinate_system if source else "phonemization_input"
    snapshot_verified = source is not None and source.snapshot_text == data.text
    boundaries = grapheme_boundaries(data.text)
    layers, warnings, failed = {}, [], False
    for name in _LAYERS:
        records = getattr(data, name)
        if records is None:
            continue
        if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
            raise TypeError(f"{name} must be a list of dictionaries.")
        current = []
        for item in records:
            start, end = item.get("start"), item.get("end")
            if type(start) is not int or type(end) is not int:
                raise ValueError(f"{name} offsets must be integer code-point positions.")
            if "required" in item and type(item["required"]) is not bool:
                raise TypeError("required must be a boolean.")
            stale = (
                stale_source
                or item.get("snapshot_text", data.text) != data.text
                or item.get("coordinate_system", coordinates)
                not in (coordinates, "phonemization_input")
                or any(
                    item[key] != data.text[start:end] for key in ("text", "surface") if key in item
                )
                or not (
                    snapshot_verified
                    or item.get("snapshot_text") == data.text
                    or any(key in item for key in ("text", "surface"))
                )
            )
            if stale:
                warnings.append(
                    ProcessingWarning(
                        "STALE_ANNOTATION",
                        f"No matching current text evidence for {name}.",
                        (start, end) if 0 <= start <= end <= len(data.text) else None,
                    )
                )
                failed |= (
                    strict
                    or (name == "annotations" and required(item))
                    or item.get("required", name == "stress_annotations")
                )
            else:
                if (
                    not 0 <= start <= end <= len(data.text)
                    or start not in boundaries
                    or end not in boundaries
                ):
                    raise ValueError(f"{name} range must follow current grapheme boundaries.")
                current.append(item)
        if name == "language_spans":
            validate_layer(
                data.text, name, [{"detected_language": "und", **item} for item in current]
            )
        else:
            validate_layer(data.text, name, current)
        layers[name] = current
    if stale_source or (
        source is not None and source.offset_mapping is not None and not snapshot_verified
    ):
        warnings.append(
            ProcessingWarning("STALE_SOURCE", "Source snapshot or mapping could not be verified.")
        )
        failed |= strict
        source = replace(source, offset_mapping=None, snapshot_text=data.text)

    data = replace(data, source=source, **layers)
    if any(left["end"] > right["start"] for left, right in pairwise(data.sentences or [])):
        raise ValueError("Sentence ranges must be ordered and nonoverlapping.")
    for item in data.stress_annotations or []:
        start, end, vowel = item["start"], item["end"], item.get("vowel_offset")
        if (
            type(vowel) is not int
            or not start <= vowel < end
            or not VOWELS.fullmatch(data.text[vowel])
            or vowel not in boundaries
        ):
            raise ValueError("vowel_offset must refer to a vowel in the stress annotation.")
        mark = item.get("mark_offset")
        if mark is not None and (
            type(mark) is not int
            or not vowel < mark < end
            or data.text[mark] != ACUTE
            or mark != vowel + 1
        ):
            raise ValueError("mark_offset must refer to a U+0301 after the annotated vowel.")
    for item in data.annotations or []:
        if not isinstance(item.get("kind"), str):
            raise TypeError("Each annotation requires a string kind.")
        if item["kind"] == "language":
            language_tag(item.get("language"))
    return data, warnings, failed
