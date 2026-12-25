"""Build contiguous routes without cutting lexical or protected ranges."""

from bisect import bisect_right
from dataclasses import dataclass, replace
from itertools import pairwise

import regex

from ..core.annotations import ProcessingWarning
from ..core.languages import language_tag
from .config import PhonemizationConfig
from .contracts import PhonemizationInput, PhoneticUnit
from .validation import LETTER, WORD, grapheme_boundaries, required

_NON_LANGUAGE = {None, "und", "zxx", "mul"}
_PROTECTED = regex.compile(
    r"(?i)(?:https?://|www\.)[^\s<>]+|[\w.+%-]+@[\w.-]+\.[a-z]{2,}"
    r"|\b(?:[\w-]+\.)+[a-z]{2,}(?:/[^\s<>]*)?(?!\w)"
    r"|\b\p{L}[\p{L}\p{N}]*(?:\+\+|#)(?!\w)"
    r"|\b[\p{L}\p{N}_]+(?:::[\p{L}\p{N}_]+)+"
    r"|[$€£₴]\s*\p{N}+(?:[.,]\p{N}+)?"
    r"|</?\p{L}[^<>]*>|\[\[[^\[\]]+\]\]"
    r"|(?<!\w)(?:[+$€£₴]\s*)?\p{N}+(?:[.,:/+-]\p{N}+)+"
    r"|\b\p{N}+(?:[.,]\p{N}+)? *(?:kg|km|cm|mm|gb|mb|hz|кг|км|см|мм|м|г|грн|USD|EUR|%)(?!\w)"
)
_UNSPOKEN = regex.compile(r"[^\s\p{P}]")
_LATIN = regex.compile(r"\p{sc=Latin}")
_CYRILLIC = regex.compile(r"\p{sc=Cyrillic}")
_NON_LATIN_LETTER = regex.compile(r"(?V1)[\p{L}--[\p{scx=Latin}\p{sc=Common}]]")
_NON_CYRILLIC_LETTER = regex.compile(r"(?V1)[\p{L}--[\p{scx=Cyrillic}\p{sc=Common}]]")
_LITERAL = {
    "pause": "PAUSE",
    "non_speech": "NON_SPEECH",
    "word_boundary": "WORD_BOUNDARY",
    "sentence_boundary": "SENTENCE_BOUNDARY",
}
_RAW_DIRECTIVES = {"no_process", "no-process", "protected"}
_DIRECTIVES = _RAW_DIRECTIVES | _LITERAL.keys() | {"pronunciation"}


@dataclass(frozen=True, slots=True)
class Chunk:
    start: int
    end: int
    language: str | None
    problem: str | None = None
    annotation: dict | None = None


def spoken_language(tag: str | None) -> str | None:
    tag = language_tag(tag) if tag is not None else None
    return None if tag in _NON_LANGUAGE else tag


def language_route(routes: dict[str, str], language: str, default: str | None = None) -> str | None:
    return routes.get(language, routes.get(language.split("-")[0], default))


def _script_mismatch(value: str, language: str) -> bool:
    base = language.split("-")[0]
    if base in {"uk", "ru", "be", "bg"}:
        return bool(_NON_CYRILLIC_LETTER.search(value))
    if base in {"en", "pl", "de", "fr", "es", "it"}:
        return bool(_NON_LATIN_LETTER.search(value))
    return bool(_LATIN.search(value) and _CYRILLIC.search(value))


def _language(hint: dict, span: dict, context: str) -> str:
    if language := spoken_language(hint.get("language")):
        return language
    if language := spoken_language(span.get("pronunciation_language")):
        return language
    confidence = span.get("confidence")
    if (confidence is None or (type(confidence) in (int, float) and confidence >= 0.8)) and (
        language := spoken_language(span.get("detected_language"))
    ):
        return language
    return spoken_language(span.get("context_language")) or context


def _lookup(records: list[dict]):
    ordered = sorted(records, key=lambda record: record["start"])
    starts = [record["start"] for record in ordered]

    def locate(start: int, end: int) -> dict:
        index = bisect_right(starts, start) - 1
        return ordered[index] if index >= 0 and end <= ordered[index]["end"] else {}

    return locate


def plan(
    data: PhonemizationInput, config: PhonemizationConfig
) -> tuple[list[Chunk], dict[int, list[PhoneticUnit]], list[ProcessingWarning], bool]:
    text = data.text
    graphemes = sorted(grapheme_boundaries(text))
    boundaries = set(graphemes)
    words = [word.span() for word in WORD.finditer(text)]
    protected = [match.span() for match in _PROTECTED.finditer(text)]
    raw_annotations = [item for item in data.annotations or [] if item["kind"] in _RAW_DIRECTIVES]
    protected.extend(
        (item["start"], item["end"]) for item in raw_annotations if item["start"] < item["end"]
    )
    native_protected = []
    for item in data.protected_ranges or []:
        target = native_protected if item.get("kind") in {"abbreviation", "initials"} else protected
        target.append((item["start"], item["end"]))
    lexical = sorted(
        (
            graphemes[bisect_right(graphemes, start) - 1],
            end if end in boundaries else graphemes[bisect_right(graphemes, end)],
        )
        for start, end in [*words, *protected, *native_protected]
    )
    atomic = []
    for start, end in lexical:
        if atomic and start < atomic[-1][1]:
            atomic[-1] = (atomic[-1][0], max(end, atomic[-1][1]))
        else:
            atomic.append((start, end))
    atomic_starts = [start for start, _ in atomic]

    def blocked(point: int) -> bool:
        index = bisect_right(atomic_starts, point) - 1
        return index >= 0 and atomic[index][0] < point < atomic[index][1]

    warnings, failed, events, directives = [], False, {}, []
    language_annotations, language_spans, sentences = [], [], []
    cuts = {0, len(text)}
    for name, records, accepted in (
        (
            "language",
            [a for a in data.annotations or [] if a["kind"] == "language"],
            language_annotations,
        ),
        ("span", data.language_spans or [], language_spans),
        ("sentence", data.sentences or [], sentences),
        (
            "directive",
            raw_annotations
            + [
                item
                for item in data.annotations or []
                if item["kind"] not in _RAW_DIRECTIVES | {"language"}
            ],
            directives,
        ),
    ):
        for item in records:
            start, end = item["start"], item["end"]
            kind = item.get("kind")
            if name == "directive" and kind in {"block", "structure"}:
                continue
            candidate = name != "directive" or kind in _DIRECTIVES
            overlaps = (
                start < end
                and name in {"directive", "language"}
                and any(
                    previous["start"] < end and start < previous["end"] for previous in accepted
                )
            )
            if (
                not candidate
                or overlaps
                or blocked(start)
                or blocked(end)
                or (start == end and kind not in _LITERAL)
                or (kind in _LITERAL and (start != end or name != "directive"))
            ):
                obligatory = item.get("required", False) or (
                    name in {"directive", "language"} and required(item)
                )
                warnings.append(
                    ProcessingWarning(
                        "REQUIRED_ANNOTATION_UNAPPLIED" if obligatory else "UNSAFE_ROUTE_BOUNDARY",
                        f"Cannot apply {kind or name} at this range without an ambiguous split.",
                        (start, end),
                    )
                )
                failed |= config.unsupported_language_policy == "strict"
                continue
            if name == "directive" and kind in _LITERAL:
                events.setdefault(start, []).append(
                    PhoneticUnit(
                        start,
                        end,
                        "",
                        _LITERAL[kind],
                        metadata=dict(item),
                    )
                )
                cuts.add(start)
            else:
                accepted.append(item)
                if name == "sentence":
                    cuts.update((start, end))

    usable = []
    for directive in directives:
        start, end = directive["start"], directive["end"]
        if directive["kind"] == "pronunciation" and any(start < cut < end for cut in cuts):
            warnings.append(
                ProcessingWarning(
                    "REQUIRED_ANNOTATION_UNAPPLIED"
                    if required(directive)
                    else "UNSAFE_ROUTE_BOUNDARY",
                    "Pronunciation override crosses a sentence or event boundary.",
                    (start, end),
                )
            )
            failed |= config.unsupported_language_policy == "strict"
        else:
            usable.append(directive)
    barriers = set(cuts)
    directive_at = _lookup(usable)
    language_hint_at = _lookup(language_annotations)
    span_at = _lookup(language_spans)
    sentence_at = _lookup(sentences)
    context = spoken_language(data.context_language) or language_tag(config.default_language)
    for start, end in atomic:
        cuts.update((start, end))
    for item in usable:
        cuts.update((item["start"], item["end"]))
    chunks = []
    protected_ends = sorted(protected)
    protected_starts = [start for start, _ in protected_ends]
    furthest = 0
    max_ends = []
    for _, end in protected_ends:
        furthest = max(furthest, end)
        max_ends.append(furthest)
    for start, end in pairwise(sorted(cuts)):
        value = text[start:end]
        directive = directive_at(start, end) or None
        left = directive["start"] if directive else start
        right = directive["end"] if directive else end
        language = _language(
            language_hint_at(left, right),
            span_at(left, right),
            spoken_language(sentence_at(start, end).get("context_language")) or context,
        )
        protected_index = bisect_right(protected_starts, end - 1) - 1
        problem = None
        if directive is not None:
            if directive["kind"] in _RAW_DIRECTIVES:
                problem = "NO_PROCESS"
            language = spoken_language(directive.get("language")) or language
        elif (protected_index >= 0 and start < max_ends[protected_index]) or regex.search(
            r"\p{N}|[_/]", value
        ):
            problem = "UNNORMALIZED_TEXT"
        elif LETTER.search(value):
            if _script_mismatch(value, language):
                problem = "AMBIGUOUS_LANGUAGE"
        elif _UNSPOKEN.search(value):
            problem = "UNSUPPORTED_SYMBOL"
        else:
            language = None
        chunks.append(Chunk(start, end, language, problem, directive))

    merged: list[Chunk] = []
    for chunk in chunks:
        if merged and chunk.start not in barriers:
            previous = merged[-1]
            same_route = chunk.annotation is previous.annotation and (
                chunk.language,
                chunk.problem,
            ) == (previous.language, previous.problem)
            if same_route or (
                previous.annotation is None
                and previous.problem is None
                and chunk.annotation is None
                and chunk.problem is None
                and (chunk.language is None or previous.language is None)
            ):
                merged[-1] = replace(
                    previous, end=chunk.end, language=previous.language or chunk.language
                )
                continue
        merged.append(chunk)
    return merged, events, warnings, failed
