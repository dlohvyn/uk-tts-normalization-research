"""Input coordinates, boundary indexing, and lossless atomic tokenization."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, replace
from itertools import pairwise
from unicodedata import category

from .contracts import (
    AtomicToken,
    DetectionConfig,
    DetectionInput,
    InputValidationError,
    Interval,
    LanguageSpan,
    NodeType,
)


def _union(ranges):
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            left, right = merged[-1]
            merged[-1] = (left, max(right, end))
        else:
            merged.append((start, end))
    return tuple(merged)


class DetectionInputValidator:
    def validate(self, input_data: DetectionInput) -> DetectionInput:
        if not isinstance(input_data, DetectionInput) or not isinstance(input_data.text, str):
            raise InputValidationError("Expected DetectionInput with a Python string.")
        size = len(input_data.text)

        def validate_range(start, end):
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= size:
                raise InputValidationError(f"Invalid range [{start!r}, {end!r}).")

        def validate_language(language):
            if not isinstance(language, str) or not language.strip():
                raise InputValidationError("Expected a nonempty language tag.")

        if input_data.language is not None:
            validate_language(input_data.language)
        for values in (
            input_data.hard_boundaries,
            input_data.protected_ranges,
            input_data.language_spans,
        ):
            if not isinstance(values, (list, tuple)):
                raise InputValidationError("Expected a sequence of input boundaries or spans.")
        for point in input_data.hard_boundaries:
            if type(point) is not int or not 0 <= point <= size:
                raise InputValidationError(f"Invalid hard boundary {point!r}.")
        for interval in input_data.protected_ranges:
            if not isinstance(interval, (list, tuple)) or len(interval) != 2:
                raise InputValidationError("Expected a protected start/end pair.")
            validate_range(*interval)
        for span in input_data.language_spans:
            if not isinstance(span, LanguageSpan):
                raise InputValidationError("Expected LanguageSpan.")
            validate_range(span.start, span.end)
            validate_language(span.language)

        spans = []
        for span in sorted(input_data.language_spans, key=lambda item: (item.start, item.end)):
            if spans and span.start <= spans[-1].end:
                previous = spans[-1]
                if previous.language == span.language:
                    spans[-1] = replace(previous, end=max(previous.end, span.end))
                    continue
                if span.start < previous.end:
                    raise InputValidationError("Overlapping spans have conflicting language tags.")
            spans.append(span)
        return replace(
            input_data,
            hard_boundaries=tuple(sorted(set(input_data.hard_boundaries))),
            protected_ranges=_union(input_data.protected_ranges),
            language_spans=tuple(spans),
        )


@dataclass(frozen=True, slots=True)
class BoundaryIndex:
    positions: tuple[int, ...]
    protected_ranges: tuple[Interval, ...]
    blocked_character_ranges: tuple[Interval, ...] = ()

    def crosses(self, start: int, end: int) -> bool:
        return bisect_right(self.positions, start) < bisect_left(self.positions, end)

    @staticmethod
    def _intersects(ranges: tuple[Interval, ...], start: int, end: int) -> bool:
        if start >= end:
            return False
        index = bisect_left(ranges, (end,)) - 1
        return index >= 0 and ranges[index][1] > start

    def is_protected(self, start: int, end: int) -> bool:
        return self._intersects(self.protected_ranges, start, end)

    def is_blocked(self, start: int, end: int) -> bool:
        return self.is_protected(start, end) or self._intersects(
            self.blocked_character_ranges, start, end
        )


class BoundaryBuilder:
    def build(self, input_data: DetectionInput, config: DetectionConfig) -> BoundaryIndex:
        chars = frozenset(config.hard_boundary_chars)
        positions = {0, len(input_data.text), *input_data.hard_boundaries}
        for start, end in input_data.protected_ranges:
            positions.update((start, end))
        blocked = []
        for index, char in enumerate(input_data.text):
            if char in chars:
                positions.update((index, index + 1))
                blocked.append((index, index + 1))
        return BoundaryIndex(tuple(sorted(positions)), input_data.protected_ranges, _union(blocked))


# U+02BC is itself a modifier letter. All three apostrophes are internal only.
_APOSTROPHES = frozenset("'’ʼ")


def _letter(char: str) -> bool:
    return char.isalpha() and char not in _APOSTROPHES


class UnicodeAtomicTokenizer:
    """Group Python Unicode Nd digits and letters within each hard interval."""

    def tokenize(self, text: str, *, boundaries: BoundaryIndex) -> tuple[AtomicToken, ...]:
        tokens = []
        for left, right in pairwise(boundaries.positions):
            start = left
            while start < right:
                char = text[start]
                end = start + 1
                if char.isspace():
                    start = end
                    continue
                if char.isdecimal():
                    kind = NodeType.DIGIT
                    while end < right and text[end].isdecimal():
                        end += 1
                elif _letter(char):
                    kind = NodeType.WORD
                    while end < right:
                        following = text[end]
                        if not (
                            _letter(following)
                            or category(following).startswith("M")
                            or (
                                following in _APOSTROPHES
                                and end + 1 < right
                                and _letter(text[end + 1])
                            )
                        ):
                            break
                        end += 1
                else:
                    kind = NodeType.SYMBOL
                tokens.append(AtomicToken(len(tokens), kind, start, end))
                start = end
        return tuple(tokens)
