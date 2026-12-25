"""P0 text operations for plain Unicode input."""

import unicodedata
from typing import Any

from .mapping import (
    _mapped_character,
    _MappedCharacter,
    _record_transformation,
)


def normalize_line_endings(
    characters: list[_MappedCharacter],
    source_text: str,
    transformations: list[dict[str, Any]],
) -> list[_MappedCharacter]:
    """Convert supported newline representations to LF, preserving each boundary."""
    result: list[_MappedCharacter] = []
    index = 0

    while index < len(characters):
        character = characters[index]
        if character.value == "\r":
            if index + 1 < len(characters) and characters[index + 1].value == "\n":
                consumed = characters[index : index + 2]
                rule_id = "normalize_crlf_to_lf"
                index += 2
            else:
                consumed = [character]
                rule_id = "normalize_cr_to_lf"
                index += 1
            _record_transformation(transformations, source_text, rule_id, consumed, "\n")
            result.append(_mapped_character("\n", consumed))
            continue

        if character.value in {"\u0085", "\u2028"}:
            rule_id = (
                "normalize_nel_to_lf"
                if character.value == "\u0085"
                else "normalize_line_separator_to_lf"
            )
            _record_transformation(transformations, source_text, rule_id, [character], "\n")
            result.append(_mapped_character("\n", [character]))
            index += 1
            continue

        if character.value == "\u2029":
            _record_transformation(
                transformations,
                source_text,
                "normalize_paragraph_separator_to_lf",
                [character],
                "\n\n",
            )
            result.extend(
                [
                    _mapped_character("\n", [character]),
                    _mapped_character("\n", [character]),
                ]
            )
            index += 1
            continue

        result.append(character)
        index += 1

    return result


def remove_leading_bom(
    characters: list[_MappedCharacter],
    source_text: str,
    transformations: list[dict[str, Any]],
) -> list[_MappedCharacter]:
    """Remove a leading BOM run without touching BOMs elsewhere in the text."""
    end = 0
    while end < len(characters) and characters[end].value == "\ufeff":
        end += 1

    if end == 0:
        return characters

    _record_transformation(
        transformations,
        source_text,
        "remove_leading_bom",
        characters[:end],
        "",
    )
    return characters[end:]


def remove_technical_noise(
    characters: list[_MappedCharacter],
    source_text: str,
    transformations: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> list[_MappedCharacter]:
    """Apply the explicit P0 policy for controls, soft hyphens, and warnings."""
    result: list[_MappedCharacter] = []

    for character in characters:
        value = character.value
        codepoint = ord(value)

        if value in {"\u000b", "\u000c"}:
            rule_id = (
                "normalize_vertical_tab_to_lf" if value == "\u000b" else "normalize_form_feed_to_lf"
            )
            _record_transformation(transformations, source_text, rule_id, [character], "\n")
            result.append(_mapped_character("\n", [character]))
        elif codepoint < 0x20 and value not in {"\t", "\n", "\r"}:
            _record_transformation(
                transformations,
                source_text,
                "remove_c0_control",
                [character],
                "",
            )
        elif codepoint == 0x7F:
            _record_transformation(transformations, source_text, "remove_del", [character], "")
        elif codepoint == 0x00AD:
            _record_transformation(
                transformations,
                source_text,
                "remove_soft_hyphen",
                [character],
                "",
            )
        elif 0x80 <= codepoint <= 0x9F and codepoint != 0x85:
            warnings.append(
                {
                    "code": "C1_CONTROL_PRESERVED",
                    "rule_id": "preserve_c1_control",
                    "source_range": [character.source_start, character.source_end],
                    "codepoint": f"U+{codepoint:04X}",
                    "message": "C1 control preserved; it may mark a boundary or encoding problem.",
                }
            )
            result.append(character)
        elif codepoint == 0xFFFD:
            warnings.append(
                {
                    "code": "REPLACEMENT_CHARACTER",
                    "rule_id": "preserve_replacement_character",
                    "source_range": [character.source_start, character.source_end],
                    "codepoint": "U+FFFD",
                    "message": "Replacement character preserved; source text may be damaged.",
                }
            )
            result.append(character)
        else:
            result.append(character)

    return remove_leading_bom(result, source_text, transformations)


def normalize_nfc(
    characters: list[_MappedCharacter],
    source_text: str,
    transformations: list[dict[str, Any]],
) -> list[_MappedCharacter]:
    """Normalize canonical sequences to NFC and map each result to its source range."""
    result: list[_MappedCharacter] = []
    cluster: list[_MappedCharacter] = []

    def flush(normalized: str | None = None) -> None:
        if not cluster:
            return

        before = "".join(character.value for character in cluster)
        output = normalized if normalized is not None else unicodedata.normalize("NFC", before)
        if output == before:
            result.extend(cluster)
        else:
            _record_transformation(
                transformations,
                source_text,
                "normalize_unicode_nfc",
                cluster,
                output,
            )
            result.extend(_mapped_character(value, cluster) for value in output)
        cluster.clear()

    for character in characters:
        if cluster and unicodedata.combining(character.value) == 0:
            cluster_text = "".join(item.value for item in cluster)
            cluster_nfc = unicodedata.normalize("NFC", cluster_text)
            separate = cluster_nfc + unicodedata.normalize("NFC", character.value)
            joined = unicodedata.normalize("NFC", cluster_text + character.value)
            if joined == separate:
                flush(cluster_nfc)
        cluster.append(character)

    flush()
    return result


def _is_horizontal_whitespace(character: _MappedCharacter) -> bool:
    return character.value == "\t" or unicodedata.category(character.value) == "Zs"


def _normalize_line(
    characters: list[_MappedCharacter],
    source_text: str,
    transformations: list[dict[str, Any]],
) -> list[_MappedCharacter]:
    first = 0
    while first < len(characters) and _is_horizontal_whitespace(characters[first]):
        first += 1

    end = len(characters)
    while end > first and _is_horizontal_whitespace(characters[end - 1]):
        end -= 1

    if first:
        _record_transformation(
            transformations,
            source_text,
            "trim_line_horizontal_whitespace",
            characters[:first],
            "",
        )
    if end < len(characters):
        _record_transformation(
            transformations,
            source_text,
            "trim_line_horizontal_whitespace",
            characters[end:],
            "",
        )

    result: list[_MappedCharacter] = []
    index = first
    while index < end:
        if not _is_horizontal_whitespace(characters[index]):
            result.append(characters[index])
            index += 1
            continue

        run_end = index + 1
        while run_end < end and _is_horizontal_whitespace(characters[run_end]):
            run_end += 1
        run = characters[index:run_end]
        before = "".join(character.value for character in run)

        if before == " ":
            result.append(run[0])
        else:
            rule_id = (
                "collapse_horizontal_whitespace"
                if len(run) > 1
                else "normalize_horizontal_whitespace"
            )
            _record_transformation(transformations, source_text, rule_id, run, " ")
            result.append(_mapped_character(" ", run))
        index = run_end

    return result


def normalize_horizontal_whitespace(
    characters: list[_MappedCharacter],
    source_text: str,
    transformations: list[dict[str, Any]],
) -> list[_MappedCharacter]:
    """Normalize TAB and Unicode Zs within lines while preserving every LF."""
    result: list[_MappedCharacter] = []
    line: list[_MappedCharacter] = []

    for character in characters:
        if character.value == "\n":
            result.extend(_normalize_line(line, source_text, transformations))
            result.append(character)
            line = []
        else:
            line.append(character)

    result.extend(_normalize_line(line, source_text, transformations))
    return result
