"""Bounded automatic analysis of alternative span and class hypotheses.

Classification scores and verbalization costs are separate. No context
ranking, no automatic selection, no implicit conversion of unknown spans.
"""
from dataclasses import dataclass, replace
import math
import re

from pynini.lib import rewrite

from .class_routed import _literal, _token_lattice, probe_span
from .contracts import Span, align_tokens, parse_tokens
from .candidates import Candidate
from .date_routing import prepare_date_tags, resolve_format_locale
from .reading_policy import ReadingProfile, resolve_profile
from .sentence_candidates import (_cache_path, _classifier_for, classify_sentence,
                                  extract_candidates, MAX_CANDIDATES)

MAX_PATHS = 32
MAX_PROBES = 64
MAX_INPUT_CHARS = 4096


@dataclass(frozen=True)
class ClassificationPath:
    path_id: int
    cost: float
    primary: bool
    spans: tuple[Span, ...]


@dataclass(frozen=True)
class Alternative:
    alternative_id: int
    span: Span
    interpretation: str | None
    candidates: tuple[Candidate, ...]
    path_ids: tuple[int, ...]
    source: str
    candidate_limit_reached: bool


@dataclass(frozen=True)
class AnalysisResult:
    text: str
    profile: str
    format_locale: str | None
    paths: tuple[ClassificationPath, ...]
    alternatives: tuple[Alternative, ...]
    path_limit_reached: bool
    probe_limit_reached: bool
    rejected_paths: int
    probes_attempted: int


def _shortlist(surface, format_locale):
    """Shape-based proposal only; the existing grammar must accept it.

    Deliberately limited to complete primary spans. Do not probe arbitrary
    substrings of protected compound expressions or all uppercase words.
    """
    if re.fullmatch(r"[0-9]{1,32}(?:[ \u00a0\u202f][0-9]{1,32})*", surface):
        return ("cardinal", "digit")
    if re.fullmatch(r"[0-9]+:[0-9]{2}(?::[0-9]{2})?", surface):
        return ("time", "duration")
    if re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}", surface):
        return ("fraction", "date") if format_locale is not None else ("fraction",)
    # Full slash dates are only interpretable with a declared format locale.
    if format_locale is not None and re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{2,4}", surface):
        return ("date",)
    return ()


def _path_candidates(text, profile, directory, locale, maximum, delta):
    if not text.strip():
        return [("", 0.0, True)], False
    classifier = _classifier_for(profile, directory, locale)
    lattice = rewrite.rewrite_lattice(_literal(text), classifier)
    # One extra result detects truncation; the baseline's actual primary
    # path is explicitly retained even at an equal-cost cutoff.
    results = extract_candidates(lattice, maximum + 1)
    primary = classify_sentence(text, profile=profile, cache_dir=directory,
                                format_locale=locale)
    minimum = results[0].cost
    others = [c for c in results if c.text != primary and c.cost <= minimum + delta]
    paths = [(primary, minimum, True)]
    paths.extend((c.text, c.cost, False) for c in others[:maximum - 1])
    return paths, len(others) >= maximum or len(results) == maximum + 1


def _shared_path_candidates(text, profile, directory, locale, maximum, delta):
    if not text.strip():
        return [("", 0.0, True)], False
    classifier = _classifier_for(profile, directory, locale)
    lattice = rewrite.rewrite_lattice(_literal(text), classifier)
    results = extract_candidates(lattice, maximum + 1)
    # Same single-best operation as top_rewrite, not results[0].text:
    # sorting the N-best list changes tie resolution.
    primary = rewrite.lattice_to_top_string(lattice)
    minimum = results[0].cost
    others = [c for c in results if c.text != primary and c.cost <= minimum + delta]
    paths = [(primary, minimum, True)]
    paths.extend((c.text, c.cost, False) for c in others[:maximum - 1])
    return paths, len(others) >= maximum or len(results) == maximum + 1


def analyze_sentence(text, *, profile=ReadingProfile.STRICT, format_locale=None,
                     cache_dir=None, max_paths=8, cost_delta=2.0,
                     max_probes=32, max_candidates=8, probe=None, reuse_classifier=False):
    """Return diagnostic N-best paths and bounded automatic interpretations.

    Path alternatives can overlap. A consumer must choose compatible
    spans; paths are not independent class probabilities. Probe candidates
    never acquire synthetic classifier scores.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if len(text) > MAX_INPUT_CHARS:
        raise ValueError("Input too long; analyze presegmented text")
    for value, limit, name in ((max_paths, MAX_PATHS, "max_paths"),
                               (max_probes, MAX_PROBES, "max_probes"),
                               (max_candidates, MAX_CANDIDATES, "max_candidates")):
        if type(value) is not int or not 1 <= value <= limit:
            raise ValueError(f"{name} must be in 1..{limit}")
    if type(cost_delta) not in (int, float) or not math.isfinite(cost_delta) or cost_delta < 0:
        raise ValueError("cost_delta must be finite and nonnegative")
    profile = resolve_profile(profile)
    if profile is ReadingProfile.LEGACY:
        raise ValueError("Automatic hypotheses require nonlegacy profile")
    locale = resolve_format_locale(format_locale)
    directory = _cache_path(cache_dir)
    if type(reuse_classifier) is not bool:
        raise ValueError("reuse_classifier must be boolean")
    path_builder = _shared_path_candidates if reuse_classifier else _path_candidates
    probe = probe_span if probe is None else probe
    raw_paths, path_limit = path_builder(text, profile, directory, locale,
                                         max_paths, cost_delta)
    paths, rejected, groups = [], 0, {}
    primary_spans = ()
    def add(span, interpretation, candidates, path_id, source):
        # Same surface/class/mode with identical weighted output is merged,
        # but differing locale interpretations and candidate sets remain distinct.
        key = (span.start, span.end, span.semiotic_class, interpretation,
               span.format_locale, tuple(candidates))
        if key not in groups:
            groups[key] = Alternative(len(groups), replace(span, status="hypothesis"),
                                      interpretation, tuple(candidates), (), source,
                                      len(candidates) == max_candidates)
        item = groups[key]
        if path_id is not None and path_id not in item.path_ids:
            groups[key] = replace(item, path_ids=item.path_ids + (path_id,))
    for tagged, cost, primary in raw_paths:
        try:
            original = parse_tokens(tagged)
            spans = align_tokens(text, original, format_locale=locale)
            prepared = parse_tokens(prepare_date_tags(tagged, format_locale=locale,
                                                      cache_dir=directory))
            if len(prepared) != len(original):
                raise ValueError("Routing changed token boundaries")
            # A protected/unclassified primary span is not licensed to be
            # partially normalized by a higher-cost path.
            if not primary:
                if any(s.semiotic_class is not None and any(
                    p.semiotic_class is None and s.start < p.end and p.start < s.end
                    and (s.start, s.end) != (p.start, p.end)
                    for p in primary_spans) for s in spans):
                    rejected += 1
                    continue
            path_id = len(paths)
            pending = []
            for span, raw_token, token in zip(spans, original, prepared):
                if token.kind is None:
                    continue
                # Local readings omit surrounding punctuation. The source
                # span still records it separately for reconstruction.
                bare = replace(token, prefix="", suffix="")
                candidates = extract_candidates(_token_lattice(bare, profile, directory),
                                                 max_candidates)
                interpretation = locale if raw_token.field == "localized" else None
                pending.append((span, interpretation, candidates))
        except (ValueError, rewrite.Error):
            if primary:
                raise
            rejected += 1
            continue
        paths.append(ClassificationPath(path_id, cost, primary, spans))
        if primary:
            primary_spans = spans
        for span, interpretation, candidates in pending:
            add(span, interpretation, candidates, path_id, "classifier")

    attempted, limited = 0, False
    for span in primary_spans:
        shortlist = _shortlist(span.surface, locale)
        for kind in shortlist:
            if attempted >= max_probes:
                limited = True
                break
            attempted += 1
            # Reuse existing explicit interpretations. A failed grammar
            # match supplies no hypothesis; it does not alter source text.
            for h in probe(text, span.start, span.end, [kind], profile=profile,
                                cache_dir=directory, format_locale=locale,
                                max_candidates=max_candidates):
                add(replace(h.span, prefix=span.prefix, suffix=span.suffix),
                    h.interpretation, h.candidates, None, "explicit_probe")
        if limited:
            break
    return AnalysisResult(text, profile.value, locale, tuple(paths), tuple(groups.values()),
                          path_limit, limited, rejected, attempted)
