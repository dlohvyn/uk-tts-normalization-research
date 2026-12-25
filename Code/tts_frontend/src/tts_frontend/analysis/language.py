"""Unicode tokens and context resolution with a caller-supplied detector."""

import re
from collections import Counter
from itertools import groupby

import regex

from ..core.languages import language_tag
from .config import AnalysisConfig
from .contracts import Annotation, Evidence, LanguageDetector, ProtectedRange, Span, Token

_TOKEN = regex.compile(
    r"(?P<WORD>\p{L}[\p{L}\p{M}]*(?:['’ʼ][\p{L}\p{M}]+)*)"
    r"|(?P<NUMBER>\p{Nd}+(?:[.,]\p{Nd}+)*)|(?P<REST>\X)"
)
_SCRIPTS = {
    code: regex.compile(rf"\p{{scx={code}}}")
    for code in (
        "Latn",
        "Cyrl",
        "Grek",
        "Hani",
        "Hira",
        "Kana",
        "Arab",
        "Hebr",
        "Deva",
        "Hang",
        "Thai",
        "Armn",
        "Geor",
    )
}
_LEXICAL = {
    "uk": (set("їєіґ"), {"він", "вона", "вони", "що", "я", "це", "або"}),
    "en": (set(), {"the", "is", "this", "are", "will", "and", "you", "with"}),
    "pl": (set("łąęńśźż"), set()),
    "de": (set("ß"), set()),
    "ru": (set("ыэъё"), set()),
    "be": (set("ў"), set()),
}
_QUOTES = re.compile(r'«[^»]*»|“[^”]*”|„[^“]*“|"[^"]*"')
_NONLANGUAGE = {"web_address", "phone", "number_with_affix", "numeric", "list_marker"}


def tokenize(text: str, sentence: Span) -> list[Token]:
    tokens = []
    for match in _TOKEN.finditer(text, *sentence):
        value = match[0]
        if value.isspace():
            continue
        kind = match.lastgroup
        if kind == "REST":
            kind = (
                "PUNCT"
                if regex.match(r"\p{P}", value)
                else "SYMBOL"
                if regex.match(r"\p{S}", value)
                else "OTHER"
            )
        script = "Zyyy"
        if kind == "WORD":
            letters = regex.findall(r"\p{L}", value)
            # Modifier apostrophes do not supply independent script evidence.
            letters = [letter for letter in letters if letter not in "ʼ"]
            candidates = set(_SCRIPTS)
            for letter in letters:
                candidates.intersection_update(
                    code for code, pattern in _SCRIPTS.items() if pattern.fullmatch(letter)
                )
            script = min(candidates) if letters and candidates else "Zzzz"
        elif regex.fullmatch(r"\p{M}+", value):
            script = "Zinh"
        tokens.append(Token(*match.span(), kind, script))
    return tokens


def dominant(labels: list[str]) -> str:
    counts = Counter(label for label in labels if label not in {"zxx", "und"})
    if not counts:
        return "zxx" if labels and all(label == "zxx" for label in labels) else "und"
    top = counts.most_common(2)
    return top[0][0] if len(top) == 1 or top[0][1] > top[1][1] else "und"


def _lexical(word: str) -> str | None:
    word = word.casefold()
    matches = [
        code
        for code, (letters, words) in _LEXICAL.items()
        if word in words or not letters.isdisjoint(word)
    ]
    return matches[0] if len(matches) == 1 else None


class ContextLanguageResolver:
    def __init__(self, detector: LanguageDetector, config: AnalysisConfig):
        self.detector = detector
        self.config = config

    def _prediction(self, candidates: list[tuple[str, float]]) -> Evidence:
        if candidates:
            language, score = candidates[0]
            runner_up = candidates[1][1] if len(candidates) > 1 else 0
            if (
                score >= self.config.minimum_score
                and score - runner_up >= self.config.minimum_margin
            ):
                return Evidence(language_tag(language), "model", score)
        return Evidence()

    def resolve(
        self,
        text: str,
        sentence: Span,
        tokens: list[Token],
        annotations: list[Annotation],
        protected: list[ProtectedRange],
        default_context: str | None,
    ) -> tuple[list[tuple[Evidence, str]], Evidence]:
        quotes = [m.span() for m in _QUOTES.finditer(text, *sentence)]
        scoped = []
        quote_index = 0
        for token in tokens:
            while quote_index < len(quotes) and quotes[quote_index][1] <= token.start:
                quote_index += 1
            scope = (
                quote_index
                if quote_index < len(quotes)
                and (quotes[quote_index][0] <= token.start < quotes[quote_index][1])
                else -1
            )
            scoped.append(scope)

        hints = sorted(
            (a for a in annotations if a["kind"] == "language"),
            key=lambda a: a["end"] - a["start"],
        )
        technical = sorted(
            (r.start, r.end)
            for r in protected
            if r.kind in _NONLANGUAGE
            or (r.kind == "identifier" and any(c.isdigit() for c in text[r.start : r.end]))
        )
        technical_index, technical_end = 0, -1
        evidence = []
        words = []
        lexical = {}
        token_hints = []
        for index, token in enumerate(tokens):
            while technical_index < len(technical) and technical[technical_index][0] <= token.start:
                technical_end = max(technical_end, technical[technical_index][1])
                technical_index += 1
            hint = next(
                (a for a in hints if a["start"] <= token.start and token.end <= a["end"]), None
            )
            token_hints.append(hint["language"] if hint else None)
            neutral = token.kind != "WORD"
            item = Evidence("zxx", "neutral") if neutral else Evidence()
            if hint and not neutral:
                item = Evidence(hint["language"], "explicit")
            elif not neutral and token.end > technical_end:
                lexical[index] = _lexical(text[token.start : token.end])
                words.append(index)
            evidence.append(item)

        # Script and quote boundaries supply model candidates without becoming sentence breaks.
        groups = []
        for _, indices in groupby(words, key=lambda i: (scoped[i], tokens[i].script)):
            group = list(indices)
            width = self.config.context_window_words
            groups.extend(group[i : i + width] for i in range(0, len(group), width))
        candidates = [
            " ".join(text[tokens[i].start : tokens[i].end] for i in group) for group in groups
        ]
        unique = list(dict.fromkeys(candidates))
        batch = dict(zip(unique, self.detector.rank(unique), strict=True)) if unique else {}
        for group, phrase in zip(groups, candidates):
            prediction = self._prediction(batch[phrase])
            for index in group:
                word = text[tokens[index].start : tokens[index].end]
                clue = lexical[index]
                if clue and prediction.language in {clue, "und"}:
                    evidence[index] = Evidence(clue, "lexical")
                elif (len(group) > 1 and (len(word) == 1 or not word.isupper())) or (
                    len(word) >= 6 and word.islower() and prediction.confidence == 1
                ):
                    evidence[index] = prediction

        scope_labels: dict[int, list[str]] = {}
        for scope, item in zip(scoped, evidence):
            scope_labels.setdefault(scope, []).append(item.language)
        scope_languages = {scope: dominant(labels) for scope, labels in scope_labels.items()}
        overall = dominant([item.language for item in evidence])
        host = scope_languages.get(-1, "und")
        if host in {"und", "zxx"}:
            host = overall
        sentence_hint = next(
            (a["language"] for a in hints if a["start"] <= sentence[0] and sentence[1] <= a["end"]),
            None,
        )
        sentence_evidence = (
            Evidence(sentence_hint, "explicit")
            if sentence_hint
            else Evidence(
                host,
                "aggregate"
                if host not in {"zxx", "und"}
                else ("neutral" if host == "zxx" else "undetermined"),
            )
        )
        host = sentence_hint or host

        following: list[str | None] = [None] * len(tokens)
        next_in_scope: dict[int, str] = {}
        for index in range(len(tokens) - 1, -1, -1):
            scope = scoped[index]
            following[index] = next_in_scope.get(scope)
            if evidence[index].language not in {"und", "zxx"}:
                next_in_scope[scope] = evidence[index].language

        resolved = []
        previous_in_scope: dict[int, str] = {}
        for explicit_context, scope, item, next_language in zip(
            token_hints, scoped, evidence, following
        ):
            context = scope_languages.get(scope, "und") if scope >= 0 else host
            if item.language not in {"und", "zxx"}:
                context = item.language
                previous_in_scope[scope] = item.language
            else:
                previous_language = previous_in_scope.get(scope)
                if previous_language and next_language and previous_language != next_language:
                    resolved.append((item, explicit_context or "und"))
                    continue
                context = previous_language or next_language or context
            if context in {"zxx", "und"}:
                context = (
                    "und"
                    if scope >= 0 or overall not in {"zxx", "und"}
                    else (default_context or "und")
                )
            resolved.append((item, explicit_context or context))
        return resolved, sentence_evidence
