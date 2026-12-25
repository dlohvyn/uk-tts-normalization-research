"""Structure, protected constructs, and an optional rule-based sentence segmenter."""

import json
import re
from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from importlib.resources import files
from itertools import pairwise

from .contracts import Annotation, ProtectedRange, Span

_MARKER = re.compile(r"(?P<dialogue>—) |(?P<list_item>[-*]|\d+[.)]) ")
_ABBREVIATIONS = re.compile(r"(?<!\w)(?:[^\W\d_]+\.)+", re.UNICODE)
_INITIAL = re.compile(r"(?<!\w)(?:[^\W\d_]\. ){1,}[^\W\d_]\.(?=\s+[^\W\d_])")
_END = re.compile(r"""[.!?…。！？]+["'’»”’)\]}]*""")
_ATTRIBUTION = re.compile(r"^[—–-] +([^\W\d_])")
_PATTERNS = {
    "web_address": r"(?i)(?:https?://|www\.)[^\s<>«»“”\"]+"
    r"|(?<![\w@])[\w.+%-]+@(?:[\w-]+\.)+[a-z]{2,}(?![\w-])"
    r"|(?<![\w@])(?:[\w-]+\.)+[a-z]{2,}(?:/[^\s<>«»“”\"]*)?(?![\w-])",
    "numeric": r"(?<!\w)\d+(?:[.,:/-]\d+)+(?!\w)",
    "identifier": r"\b[^\W\d_][\w]*(?:[-_/][\w]+)+(?:\.\d+)*"
    r"|\b[vV]\d+(?:\.\d+)+",
    "phone": r"(?<!\w)\+\d{1,3}(?: +\d{2,4}){2,5}(?!\d)",
    "number_with_affix": r"(?<!\w)[$€£₴] *\d+(?:[.,]\d+)*"
    r"|\b\d+(?:[.,]\d+)* *(?:kg|km|cm|mm|GB|MB|Hz|кг|км|см|мм|м|г|грн|USD|EUR|%|[$€£₴])"
    r"(?:/[a-zа-яі]+)?(?!\w)",
}
_PROTECTED = {key: re.compile(pattern) for key, pattern in _PATTERNS.items()}


def structure(
    text: str, policy: str, annotations: list[Annotation]
) -> tuple[str, list[tuple[int, int, str]], list[tuple[int, int, str]]]:
    """Replace only soft LFs and keep all annotation offsets stable."""
    explicit = sorted(
        (a["start"], a["end"], a.get("block_type", "paragraph"))
        for a in annotations
        if a["kind"] == "block"
    )
    if any(end > next_start for (_, end, _), (next_start, _, _) in pairwise(explicit)):
        raise ValueError("Explicit block annotations must not overlap.")
    explicit_starts = [start for start, _, _ in explicit]
    cuts = {0, len(text), *(i for start, end, _ in explicit for i in (start, end))}
    output = list(text)
    boundaries = []
    for match in re.finditer(r"\n+", text):
        start, end = match.span()
        index = bisect_right(explicit_starts, start) - 1
        declared = index >= 0 and explicit[index][0] < start and end < explicit[index][1]
        current_line = text.rfind("\n", 0, start) + 1
        structural = (
            start == 0
            or end == len(text)
            or len(match[0]) > 1
            or policy == "preserve"
            or _MARKER.match(text, end)
            or _MARKER.match(text, current_line)
            or start in cuts
            or end in cuts
        )
        if structural and not declared:
            cuts.update((start, end))
            boundaries.append((start, end, "structural"))
        else:
            output[start:end] = " " * (end - start)
            boundaries.append((start, end, "soft_wrap"))

    working = "".join(output)
    blocks = []
    for start, end in pairwise(sorted(cuts)):
        start, end = trim(working, start, end)
        if start >= end:
            continue
        index = bisect_right(explicit_starts, start) - 1
        marker = _MARKER.match(working, start)
        if index >= 0 and end <= explicit[index][1]:
            kind = explicit[index][2]
        else:
            kind = marker.lastgroup if marker else "paragraph"
        blocks.append((start, end, kind))
    boundaries.extend(
        (point, point, "explicit_block") for start, end, _ in explicit for point in (start, end)
    )
    return working, blocks, sorted(set(boundaries))


def trim(text: str, start: int, end: int) -> Span:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def protected_ranges(text: str, block: Span, annotations: list[Annotation]) -> list[ProtectedRange]:
    ranges = [
        ProtectedRange(a["start"], a["end"], "annotation", source="explicit")
        for a in annotations
        if a["kind"] == "protected"
    ]
    start, end = block
    marker = _MARKER.match(text, start, end)
    if marker and marker.lastgroup == "list_item":
        ranges.append(ProtectedRange(start, marker.end(), "list_marker"))
    for kind, pattern in _PROTECTED.items():
        for match in pattern.finditer(text, start, end):
            right = match.end()
            if kind == "web_address":
                right = match.start() + len(match[0].rstrip(".,;:!?)]}'’"))
            ranges.append(ProtectedRange(match.start(), right, kind))
    for match in _INITIAL.finditer(text, start, end):
        ranges.append(ProtectedRange(*match.span(), "initials", "soft"))
        ranges.append(ProtectedRange(match.start(), match.end() - 1, "internal_initials"))
    return ranges


class RuleSentenceSegmenter:
    """Conservative punctuation and abbreviation rules for a single block."""

    method = "rules/1"

    def __init__(self, abbreviations: Mapping[str, Mapping[str, list[str]]] | None = None):
        if abbreviations is None:
            resource = files(__package__).joinpath("resources/abbreviations.json")
            abbreviations = json.loads(resource.read_text(encoding="utf-8"))
        self.prefixes = {
            word.casefold() for group in abbreviations.values() for word in group["prefix"]
        }
        self.contextual = {
            word.casefold() for group in abbreviations.values() for word in group["contextual"]
        }

    def abbreviations(self, text: str, block: Span) -> list[ProtectedRange]:
        found = []
        for match in _ABBREVIATIONS.finditer(text, *block):
            if match[0].casefold() in self.prefixes | self.contextual:
                found.append(ProtectedRange(*match.span(), "abbreviation", "soft"))
                if match[0].count(".") > 1:
                    found.append(
                        ProtectedRange(match.start(), match.end() - 1, "internal_abbreviation")
                    )
        return found

    def segment(self, text: str, block: Span, protected: list[ProtectedRange]) -> list[Span]:
        start, end = block
        sentences = []
        abbreviations = {
            item.end: item for item in protected if item.kind in {"abbreviation", "initials"}
        }
        hard_end = _hard_ends(protected)
        for match in _END.finditer(text, start, end):
            boundary = match.end()
            if boundary == end or not text[boundary].isspace():
                continue
            if hard_end(boundary) > boundary:
                continue
            following = boundary
            while following < end and text[following].isspace():
                following += 1
            if following == end:
                break
            signs = match[0]
            abbreviation = abbreviations.get(boundary)
            if abbreviation:
                word = text[abbreviation.start : boundary].casefold()
                if abbreviation.kind == "initials" and text[following].isupper():
                    continue
                if word in self.prefixes and (
                    text[following].isupper() or text[following].isdigit()
                ):
                    continue
                if word in self.contextual and text[following].islower():
                    continue
            if ("..." in signs or "…" in signs) and text[following].islower():
                continue
            if signs[-1] in "\"'’»”":
                attribution = _ATTRIBUTION.match(text[following:end])
                if text[following].islower() or (attribution and attribution[1].islower()):
                    continue
            sentences.append((start, boundary))
            start = following
        if start < end:
            sentences.append((start, end))
        return sentences


def _hard_ends(protected: list[ProtectedRange]):
    """Index the furthest hard range end among ranges starting before an offset."""
    starts, ends = [], []
    furthest = -1
    for item in sorted(protected, key=lambda item: item.start):
        if item.strength == "hard":
            furthest = max(furthest, item.end)
            starts.append(item.start)
            ends.append(furthest)

    def lookup(offset: int) -> int:
        index = bisect_left(starts, offset) - 1
        return ends[index] if index >= 0 else -1

    return lookup


def validate_sentences(text: str, block: Span, spans: list[Span], protected: list[ProtectedRange]):
    """Check injected segmenters preserve content and hard ranges."""
    cursor, end = block
    hard_end = _hard_ends(protected)
    for start, stop in spans:
        if (
            not cursor <= start < stop <= end
            or text[cursor:start].strip()
            or trim(text, start, stop) != (start, stop)
            or hard_end(stop) > stop
        ):
            raise ValueError("Sentence segmenter returned invalid ranges or split protected text.")
        cursor = stop
    if text[cursor:end].strip():
        raise ValueError("Sentence segmenter omitted text.")
