"""Select whole Ukrainian words and protect technical or user-controlled text."""

from bisect import bisect_left
from collections.abc import Iterator

import regex

from ..core.languages import language_tag
from .config import StressMarkingConfig
from .contracts import StressMarkingInput

# Match whole lexical candidates before filtering script or technical spelling.
_WORD = regex.compile(r"[\p{L}\p{M}\p{N}_]+(?:['’ʼ´\p{Pd}][\p{L}\p{M}\p{N}_]+)*")
_UK_WORD = regex.compile(r"[а-щьюяєіїґ]+(?:['’ʼ][а-щьюяєіїґ]+)*", regex.IGNORECASE)
_TECHNICAL = regex.compile(
    r"(?i)(?:\b(?:[\w+.-]+://|www\.)[^\s<>«»“”\"]+"
    r"|[\w.+-]+@(?:[\w-]+\.)+[\p{L}]{2,}"
    r"|(?<!\w)(?:[\w-]+\.)+[\p{L}]{2,}(?:/[^\s<>«»“”\"]*)?"
    r"|<[^<>\n]+>|\[\[[^\n]*?\]\]|\x60[^\x60\n]+\x60)"
)
_QUOTES = regex.compile(r'«[^»]*»|“[^”]*”|„[^“]*“|"[^"]*"')
_PROTECT_KINDS = {
    "protected",
    "no_process",
    "no-process",
    "pronunciation",
    "stress",
    "say-as",
    "phoneme",
}


def primary_language(value: str) -> str:
    return language_tag(value).split("-")[0]


def eligible_words(
    data: StressMarkingInput, config: StressMarkingConfig
) -> Iterator[tuple[int, int]]:
    """Apply explicit hints first, then current language spans or conservative context."""
    annotations = data.annotations or []
    protected = [
        (item["start"], item["end"])
        for item in annotations
        if item.get("kind") in _PROTECT_KINDS and item["start"] < item["end"]
    ]
    protected.extend((item["start"], item["end"]) for item in data.protected_ranges or [])
    protected.extend(match.span() for match in _TECHNICAL.finditer(data.text))
    blocked = sorted(protected)
    starts, ends = [], []
    for start, end in blocked:
        starts.append(start)
        ends.append(max(end, ends[-1]) if ends else end)

    hints = [item for item in annotations if item.get("kind") == "language"]
    spans = sorted(data.language_spans or [], key=lambda item: item["start"])
    quotes = [match.span() for match in _QUOTES.finditer(data.text)]
    quote_index = span_index = 0
    context = primary_language(data.context_language or config.default_language)
    for word in _WORD.finditer(data.text):
        start, end = word.span()
        if not _UK_WORD.fullmatch(word[0]) or (end < len(data.text) and data.text[end] == "´"):
            continue

        index = bisect_left(starts, end) - 1
        if index >= 0 and ends[index] > start:
            continue

        explicit = _explicit_language(hints, start, end)
        if explicit is not None:
            if explicit == "uk":
                yield start, end
            continue

        while quote_index < len(quotes) and quotes[quote_index][1] <= start:
            quote_index += 1
        quoted = quote_index < len(quotes) and quotes[quote_index][0] < end
        while span_index < len(spans) and spans[span_index]["end"] <= start:
            span_index += 1
        if span_index < len(spans) and spans[span_index]["start"] < end:
            span = spans[span_index]
            if span["start"] <= start and end <= span["end"]:
                detected = primary_language(span["detected_language"])
                # Undetermined spans carry no contrary language evidence. In conservative
                # mode the explicit Ukrainian context can resolve them, outside quotations.
                context_fallback = (
                    detected == "und"
                    and span.get("context_language") is not None
                    and primary_language(span["context_language"]) == "uk"
                    and config.missing_language_annotations_policy == "conservative"
                    and not quoted
                )
                if detected == "uk" or context_fallback:
                    yield start, end
            continue

        # A normalizer may supply verified language spans for unchanged text only.
        # Uncovered words still follow the configured missing-annotation policy.
        if (
            not quoted
            and context == "uk"
            and config.missing_language_annotations_policy == "conservative"
        ):
            yield start, end


def _explicit_language(hints: list[dict], start: int, end: int) -> str | None:
    overlapping = [item for item in hints if item["start"] < end and start < item["end"]]
    if not overlapping:
        return None
    covering = [item for item in overlapping if item["start"] <= start and end <= item["end"]]
    if not covering:
        return "und"
    size = min(item["end"] - item["start"] for item in covering)
    # A narrower explicit label wins. Equal-width conflicts or partial crossings abstain.
    labels = {
        primary_language(item["language"])
        for item in overlapping
        if item["end"] - item["start"] <= size
    }
    return labels.pop() if len(labels) == 1 else "und"
