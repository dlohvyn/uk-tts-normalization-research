"""Internal helpers for tracking code point ranges through transformations."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class _MappedCharacter:
    value: str
    source_start: int
    source_end: int


def _source_range(characters: list[_MappedCharacter]) -> tuple[int, int]:
    return (
        min(character.source_start for character in characters),
        max(character.source_end for character in characters),
    )


def _mapped_character(value: str, source: list[_MappedCharacter]) -> _MappedCharacter:
    source_start, source_end = _source_range(source)
    return _MappedCharacter(value, source_start, source_end)


def _record_transformation(
    transformations: list[dict[str, Any]],
    source_text: str,
    rule_id: str,
    before: list[_MappedCharacter],
    after: str,
) -> None:
    source_start, source_end = _source_range(before)
    transformations.append(
        {
            "rule_id": rule_id,
            "source_range": [source_start, source_end],
            "source_fragment": source_text[source_start:source_end],
            "input_fragment": "".join(character.value for character in before),
            "output_fragment": after,
        }
    )


def _offset_mapping(characters: list[_MappedCharacter]) -> dict[str, Any]:
    """Compress per-code-point provenance into range segments."""
    segments: list[dict[str, list[int]]] = []
    output_start = 0

    while output_start < len(characters):
        first = characters[output_start]
        output_end = output_start + 1
        source_start = first.source_start
        source_end = first.source_end
        mode = "range"

        if source_end - source_start == 1:
            if output_end < len(characters) and (
                characters[output_end].source_start,
                characters[output_end].source_end,
            ) == (source_start, source_end):
                while output_end < len(characters) and (
                    characters[output_end].source_start,
                    characters[output_end].source_end,
                ) == (source_start, source_end):
                    output_end += 1
            else:
                mode = "linear"
                while output_end < len(characters):
                    following = characters[output_end]
                    if (
                        following.source_end - following.source_start != 1
                        or following.source_start != source_end
                    ):
                        break
                    source_end = following.source_end
                    output_end += 1
        else:
            while output_end < len(characters):
                following = characters[output_end]
                if (following.source_start, following.source_end) != (source_start, source_end):
                    break
                output_end += 1

        segments.append(
            {
                "output_range": [output_start, output_end],
                "source_range": [source_start, source_end],
                "mode": mode,
            }
        )
        output_start = output_end

    return {
        "unit": "unicode_code_points",
        "source": "original_text",
        "segments": segments,
    }
