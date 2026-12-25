"""Class-routed candidate backend, preserving fixed-classification semantics.

Separate opt-in experiment. The monolithic baseline is not modified.
No intermediate per-span Top-K pruning in sentence composition.
"""
from dataclasses import dataclass
from functools import lru_cache

import pynini
from pynini.lib import rewrite

from .candidates import Candidate
from .contracts import Span, parse_tokens, align_tokens
from .date_routing import prepare_date_tags
from .graph_utils import cached_graph
from .numeric_grammars import GRAMMARS, grammar_relation
from .reading_policy import ReadingProfile, resolve_profile
from .sentence_candidates import classify_sentence, extract_candidates, _cache_path, MAX_CANDIDATES

SPECS = {spec.name: spec for spec in GRAMMARS}
EXPAND_CLASSES = frozenset(("cardinal", "decimal", "fraction"))


def effective_profile(kind, profile):
    """Share only the relations known to be identical in this revision."""
    if kind not in SPECS:
        raise ValueError("Unknown semiotic class")
    profile = resolve_profile(profile)
    if profile is ReadingProfile.LEGACY:
        return profile
    if profile is ReadingProfile.EXPAND and kind in EXPAND_CLASSES:
        return profile
    if profile is ReadingProfile.SIMPLIFY and kind == "money":
        return profile
    return ReadingProfile.STRICT


@lru_cache(maxsize=24)
def _class_graph(kind, profile, directory):
    return cached_graph(directory, "class_" + kind + "_" + profile.value, False,
                        lambda: grammar_relation(SPECS[kind], profile, candidates=True))


def class_graph(kind, profile=ReadingProfile.STRICT, *, cache_dir=None):
    """Read-only relation by convention; callers must not mutate."""
    return _class_graph(kind, effective_profile(kind, profile), _cache_path(cache_dir))


def _literal(text):
    return pynini.accep(pynini.escape(text))


def _token_lattice(token, profile, directory):
    if token.kind is None:
        return _literal(token.value)
    if token.kind not in SPECS:
        raise ValueError("Unsupported classified token")
    if token.field == "prepared":
        if profile is ReadingProfile.LEGACY or token.kind not in ("date", "ordinal"):
            raise ValueError("Unsupported prepared field")
        middle = _literal(token.value)
    else:
        if token.field != SPECS[token.kind].field_name:
            raise ValueError("Unexpected class field")
        middle = rewrite.rewrite_lattice(_literal(token.value),
                                          class_graph(token.kind, profile, cache_dir=directory))
    return _literal(token.prefix) + middle + _literal(token.suffix)


@dataclass(frozen=True)
class RoutedResult:
    spans: tuple[Span, ...]
    candidates: tuple[Candidate, ...]


def routed_candidates(raw, max_candidates=32, *, profile=ReadingProfile.STRICT,
                      cache_dir=None, format_locale=None):
    """One classifier path; concatenate exact output lattices then global Top-K."""
    if type(max_candidates) is not int or not 1 <= max_candidates <= MAX_CANDIDATES:
        raise ValueError("Invalid max_candidates")
    profile = resolve_profile(profile)
    directory = _cache_path(cache_dir)
    tagged = classify_sentence(raw, profile=profile, cache_dir=directory,
                               format_locale=format_locale)
    original = parse_tokens(tagged)
    spans = align_tokens(raw, original, format_locale=format_locale)
    if not original:
        return RoutedResult(spans, (Candidate("", 0.0),))
    prepared = tagged if profile is ReadingProfile.LEGACY else prepare_date_tags(
        tagged, format_locale=format_locale, cache_dir=directory)
    tokens = parse_tokens(prepared)
    if len(tokens) != len(original):
        raise ValueError("Routing changed token boundaries")
    lattice = _token_lattice(tokens[0], profile, directory)
    for token in tokens[1:]:
        lattice = lattice + _literal(" ") + _token_lattice(token, profile, directory)
    # No Cartesian product enumeration or local candidate cutoff.
    return RoutedResult(spans, tuple(extract_candidates(lattice, max_candidates)))


def normalize_routed(raw, **kwargs):
    return routed_candidates(raw, 1, **kwargs).candidates[0].text


@dataclass(frozen=True)
class Hypothesis:
    span: Span
    interpretation: str | None
    candidates: tuple[Candidate, ...]


def probe_span(text, start, end, kinds, *, profile=ReadingProfile.STRICT,
               cache_dir=None, format_locale=None, max_candidates=32):
    """Caller-proposed boundaries/classes, not automatic detection or ranking.

    Existing explicit DIGIT and positional DURATION interpretations are
    additional hypotheses, with costs local to each interpretation.
    """
    if not isinstance(text, str) or type(start) is not int or type(end) is not int:
        raise TypeError("Expected text and integer code-point offsets")
    if not 0 <= start < end <= len(text):
        raise ValueError("Invalid span offsets")
    if type(max_candidates) is not int or not 1 <= max_candidates <= MAX_CANDIDATES:
        raise ValueError("Invalid max_candidates")
    profile = resolve_profile(profile)
    if profile is ReadingProfile.LEGACY:
        raise ValueError("Explicit hypotheses require nonlegacy profile")
    from .date_routing import canonical_iso, read_routed_date, resolve_format_locale
    from .taggers.digit_sequence import digit_sequence_graph
    from .taggers.duration_positional import FORMATS, positional_duration_candidates
    from .taggers.number_formats import localized_number_relation, canonicalize_localized_number, read_number, ENGLISH
    resolve_format_locale(format_locale)
    surface = text[start:end]
    output = []
    def add(kind, interpretation, candidates):
        span = Span(start, end, surface, kind.upper(), "hypothesis",
                    SPECS[kind].field_name, format_locale=format_locale)
        output.append(Hypothesis(span, interpretation, tuple(candidates)))
    for kind in dict.fromkeys(kinds):
        if kind not in SPECS:
            raise ValueError("Unknown requested class: " + str(kind))
        try:
            value = canonical_iso(surface) if kind == "date" else surface
            if kind == "date" and format_locale is not None:
                add(kind, format_locale, [Candidate(read_routed_date(surface,
                    format_locale=format_locale, cache_dir=cache_dir), 0.0)])
            elif kind in ("cardinal", "decimal", "ordinal") and format_locale in ENGLISH:
                if kind == "ordinal":
                    add(kind, format_locale, [Candidate(read_number(surface, kind=kind,
                        format_locale=format_locale), 0.0)])
                else:
                    # Explicit request uses the canonicalizer, including ungrouped cardinal.
                    value = canonicalize_localized_number(surface, kind, format_locale)
                    add(kind, format_locale, extract_candidates(rewrite.rewrite_lattice(
                        _literal(value), class_graph(kind, profile, cache_dir=cache_dir)), max_candidates))
            elif kind == "digit":
                add(kind, "DIGIT_BY_DIGIT", extract_candidates(rewrite.rewrite_lattice(
                    _literal(surface), digit_sequence_graph()), max_candidates))
            else:
                add(kind, None, extract_candidates(rewrite.rewrite_lattice(
                    _literal(value), class_graph(kind, profile, cache_dir=cache_dir)), max_candidates))
        except rewrite.Error:
            pass  # unsupported interpretation, not a negative annotation
        if kind == "duration":
            for fmt in FORMATS:
                try:
                    add(kind, fmt, positional_duration_candidates(surface, duration_format=fmt,
                        simplify=profile is ReadingProfile.SIMPLIFY, max_candidates=max_candidates))
                except rewrite.Error:
                    pass
    return tuple(output)
