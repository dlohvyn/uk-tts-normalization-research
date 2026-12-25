"""Stage 03 inputs that explicitly forbid text normalization."""

from collections.abc import Mapping, Sequence

import regex

from .contracts import NormalizationCompatibilityError

EXPLICIT_TN_PROTECTION = "explicit_tn_protection"
_PROTECTION_KINDS = ("protected", "no_process", "no-process")


def is_tn_protection(item: Mapping[str, object]) -> bool:
    return item.get("kind") in _PROTECTION_KINDS


def explicit_protection(
    text: str,
    annotations: Sequence[Mapping] | None,
    ranges: Sequence[Mapping] | None,
) -> tuple[tuple[int, int], ...]:
    records = [item for item in annotations or () if is_tn_protection(item)]
    for item in ranges or ():
        source, kind = item.get("source"), item.get("kind")
        if "strength" in item or source == "rule" or kind == "annotation":
            if item.get("strength") in ("hard", "soft") and (
                source == "rule" or (source == "explicit" and kind == "annotation")
            ):
                continue
            raise NormalizationCompatibilityError(
                "INVALID_TN_PROTECTION", "Malformed Stage 02 protection hint."
            )
        if "kind" in item and not is_tn_protection(item):
            raise NormalizationCompatibilityError(
                "INVALID_TN_PROTECTION", "An explicit TN range has an unrecognized kind."
            )
        records.append(item)
    if not records:
        return ()
    boundaries = {0, *(match.end() for match in regex.finditer(r"\X", text))}
    intervals = []
    for item in records:
        start, end = item["start"], item["end"]
        if start >= end or start not in boundaries or end not in boundaries:
            raise NormalizationCompatibilityError(
                "INVALID_TN_PROTECTION", "TN protection requires a nonempty whole-grapheme range."
            )
        intervals.append((start, end))
    return tuple(intervals)
