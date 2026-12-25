"""Bounded sentence candidates with fixed WFST token classification.

Classification costs select segmentation only. Candidate costs measure
verbalization alternatives conditional on that segmentation.
"""
from functools import lru_cache
import os
from pathlib import Path

import pynini
from pynini.lib import rewrite

from .candidates import Candidate
from .graph_utils import cached_graph
from .reading_policy import ReadingProfile, resolve_profile
from .taggers.tokenize_and_classify import ClassifyFst
from .verbalizers.verbalize_final import VerbalizeFinalFst
from .date_routing import resolve_format_locale, prepare_date_tags

MAX_CANDIDATES = 128


def _cache_path(cache_dir):
    if cache_dir is None:
        cache_dir = os.environ.get("UK_TN_SENTENCE_CACHE_DIR") or None
    return str(Path(cache_dir).expanduser().resolve()) if cache_dir is not None else None


def _classifier_profile(profile):
    return ReadingProfile.LEGACY if profile is ReadingProfile.LEGACY else ReadingProfile.STRICT


def _validate_extensions(wfst_extensions, identifier_extensions):
    if type(wfst_extensions) is not bool or type(identifier_extensions) is not bool:
        raise ValueError("Extension flags must be boolean")
    if identifier_extensions and not wfst_extensions:
        raise ValueError("identifier_extensions requires wfst_extensions")


@lru_cache(maxsize=12)
def _raw_classifier(profile, cache_dir=None, format_locale=None, wfst_extensions=False,
                    identifier_extensions=False):
    key = "raw_classifier_" + profile.value
    if format_locale is not None:
        key += "_" + format_locale.replace("-", "_")
    if wfst_extensions:
        key += "_expressions"
        if identifier_extensions:
            key += "_identifiers"
        return cached_graph(cache_dir, key, False, lambda: ClassifyFst.build(
            raw=True, profile=profile, format_locale=format_locale, wfst_extensions=True,
            identifier_extensions=identifier_extensions), optimize=False)
    return cached_graph(cache_dir, key, False,
                        lambda: ClassifyFst.build(raw=True, profile=profile, format_locale=format_locale))


def _classifier_for(profile, path, format_locale, wfst_extensions=False, identifier_extensions=False):
    _validate_extensions(wfst_extensions, identifier_extensions)
    locale = resolve_format_locale(format_locale)
    if profile is ReadingProfile.LEGACY and locale is not None:
        raise ValueError("Explicit date format locale is not available in LEGACY")
    effective = _classifier_profile(profile)
    return _raw_classifier(effective, path, locale, wfst_extensions, identifier_extensions)


@lru_cache(maxsize=12)
def _candidate_verbalizer(profile, cache_dir=None, wfst_extensions=False, identifier_extensions=False):
    # Prepare once, whether or not FAR persistence is requested. Use Pynini
    # optimize (as the previous NeMo FAR export did), not explicit functional
    # determinization, and input-sort before composition.
    key = "candidate_verbalizer_" + profile.value
    if wfst_extensions:
        key += "_expressions" + ("_identifiers" if identifier_extensions else "")
        return cached_graph(cache_dir, key, False, lambda: VerbalizeFinalFst.build(
            candidates=True, profile=profile, wfst_extensions=True, identifier_extensions=identifier_extensions,
            base=_candidate_verbalizer(profile, cache_dir)), optimize=False)
    return cached_graph(cache_dir, key, False,
                        lambda: VerbalizeFinalFst.build(candidates=True, profile=profile))


def prepare_sentence_graphs(profile=ReadingProfile.STRICT, *, cache_dir=None, format_locale=None,
                            wfst_extensions=False, identifier_extensions=False):
    """Load or compile the profile graphs; returned FSTs are read-only by convention."""
    profile = resolve_profile(profile)
    path = _cache_path(cache_dir)
    return (_classifier_for(profile, path, format_locale, wfst_extensions, identifier_extensions),
            _candidate_verbalizer(profile, path, wfst_extensions, identifier_extensions))


def classify_sentence(raw: str, *, profile=ReadingProfile.LEGACY, cache_dir=None, format_locale=None,
                      wfst_extensions=False, identifier_extensions=False) -> str:
    """Choose one minimum-cost raw-token classification before expansion."""
    profile = resolve_profile(profile)
    _validate_extensions(wfst_extensions, identifier_extensions)
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    resolve_format_locale(format_locale)
    if profile is ReadingProfile.LEGACY and format_locale is not None:
        raise ValueError("Explicit date format locale is not available in LEGACY")
    if not raw.strip():
        return ""
    return rewrite.top_rewrite(
        pynini.accep(pynini.escape(raw)), _classifier_for(
            profile, _cache_path(cache_dir), format_locale, wfst_extensions, identifier_extensions)
    )


def generate_sentence_candidates(raw: str, max_candidates: int = 32, *,
                                 profile=ReadingProfile.LEGACY, cache_dir=None, format_locale=None,
                                 wfst_extensions=False, identifier_extensions=False) -> list[Candidate]:
    """Return up to K distinct complete sentences, lowest WFST costs first.

    Only registered numeric tags expand. Plain/protected tokens have zero incremental
    cost. At an equal-cost cutoff, OpenFst may choose any tied candidates.
    A classification/verbalization failure raises rather than silently
    dropping or changing input.
    """
    if type(max_candidates) is not int or not 1 <= max_candidates <= MAX_CANDIDATES:
        raise ValueError(f"max_candidates must be an integer in [1, {MAX_CANDIDATES}]")
    profile = resolve_profile(profile)
    tagged = classify_sentence(raw, profile=profile, cache_dir=cache_dir, format_locale=format_locale,
                               wfst_extensions=wfst_extensions, identifier_extensions=identifier_extensions)
    if not tagged:
        return [Candidate("", 0.0)]
    if profile is not ReadingProfile.LEGACY:
        tagged = prepare_date_tags(tagged, format_locale=format_locale, cache_dir=cache_dir)
    lattice = rewrite.rewrite_lattice(
        pynini.accep(pynini.escape(tagged)), _candidate_verbalizer(
            profile, _cache_path(cache_dir), wfst_extensions, identifier_extensions)
    )
    return extract_candidates(lattice, max_candidates)


def extract_candidates(lattice, max_candidates):
    """Extract unique candidates from an already composed lattice."""
    paths = pynini.shortestpath(lattice, nshortest=max_candidates, unique=True)
    best = {}
    for _, spoken, weight in paths.paths().items():
        cost = float(weight)
        best[spoken] = min(best.get(spoken, float("inf")), cost)
    if not best:
        raise rewrite.Error("Sentence candidate lattice has no output")
    return [Candidate(text, cost) for text, cost in
            sorted(best.items(), key=lambda item: (item[1], item[0]))]


def normalize_sentence(raw: str, *, profile=ReadingProfile.STRICT, cache_dir=None, format_locale=None,
                       wfst_extensions=False, identifier_extensions=False) -> str:
    """Policy-aware top-one WFST API (strict by default, partial Core scope)."""
    return generate_sentence_candidates(raw, 1, profile=profile, cache_dir=cache_dir,
                                        format_locale=format_locale, wfst_extensions=wfst_extensions,
                                        identifier_extensions=identifier_extensions)[0].text
