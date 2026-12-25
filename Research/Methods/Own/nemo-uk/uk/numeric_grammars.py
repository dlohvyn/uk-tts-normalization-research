"""Shared class registry for deterministic and fixed-classification TN.

Each class supplies a complete-token written-to-spoken relation; optional
candidate relations must cover the same accepted input domain. The registry
owns the common NeMo token serialization, not the linguistic rules.
"""
from dataclasses import dataclass
from pynini.lib import pynutil
from functools import lru_cache
from typing import Callable

import pynini

from .candidates import candidate_graph
from .graph_utils import GraphFst, NEMO_CHAR, field, read_field
from .taggers.cardinal import cardinal_graph
from .taggers.cardinal_extended import large_cardinal_graph
from .taggers.digit import leading_zero_graph
from .taggers.decimal import decimal_graph, decimal_candidate_graph
from .taggers.ordinal import written_ordinal_graph, ordinal_candidate_graph
from .taggers.ordinal_extended import extended_written_ordinal_graph
from .taggers.number_formats import ENGLISH, localized_number_relation
from .taggers.fraction import fraction_graph
from .taggers.fraction_extended import extended_fraction_graph
from .taggers.scales import scaled_graph, KINDS
from .taggers.ranges import range_graph
from .taggers.composite_scale_range import composite_scale_range_graph
from .taggers.measure import measure_graph, measure_candidate_graph
from .taggers.measure_composite import measure_composite_graph
from .taggers.money import money_graph
from .taggers.money_policy import money_policy_graph
from .taggers.money_composite import money_composite_graph
from .reading_policy import ReadingProfile, resolve_profile, permits, MEASURE_SEPARATOR, SCALE_EXPANSION
from .taggers.date import date_graph
from .taggers.date_extended import date_extended_graph, localized_date_relation
from .taggers.time import time_graph
from .taggers.time_extended import time_extended_graph
from .taggers.duration import duration_graph
from .taggers.duration_extended import duration_extended_graph
from .taggers.abbreviation import abbreviation_graph, abbreviation_candidate_graph
from .taggers.letters import letters_graph, letters_candidate_graph
from .taggers.symbol import symbol_graph, symbol_candidate_graph
from .taggers.lexical_extended import lexical_extended_graph


@dataclass(frozen=True)
class NumericGrammar:
    name: str
    field_name: str
    default: Callable[[], pynini.Fst]
    candidates: Callable[[], pynini.Fst] | None = None


GRAMMARS = (
    NumericGrammar("cardinal", "integer", cardinal_graph, candidate_graph),
    NumericGrammar("digit", "digits", leading_zero_graph),
    NumericGrammar("decimal", "value", decimal_graph, decimal_candidate_graph),
    NumericGrammar("ordinal", "value", written_ordinal_graph, ordinal_candidate_graph),
    NumericGrammar("fraction", "value", fraction_graph),
    NumericGrammar("measure", "value", measure_graph, measure_candidate_graph),
    NumericGrammar("money", "value", money_graph),
    NumericGrammar("date", "value", date_graph),
    NumericGrammar("time", "value", time_graph),
    NumericGrammar("duration", "value", duration_graph),
    NumericGrammar("abbreviation", "value", abbreviation_graph, abbreviation_candidate_graph),
    NumericGrammar("letters", "value", letters_graph, letters_candidate_graph),
    NumericGrammar("symbol", "value", symbol_graph, symbol_candidate_graph),
)


def grammar_relation(spec, profile=ReadingProfile.LEGACY, candidates=False):
    profile = resolve_profile(profile)
    if spec.name == "money":
        base = money_policy_graph(profile, candidates=candidates)
        if profile is not ReadingProfile.LEGACY:
            base = (base | composite_scale_range_graph("money") | money_composite_graph()).optimize()
        return base
    if spec.name in KINDS and profile is not ReadingProfile.LEGACY:
        base = extended_fraction_graph() if spec.name == "fraction" else (
            (spec.candidates or spec.default)() if candidates else spec.default())
        if spec.name == "cardinal":
            base |= large_cardinal_graph()
        expansion = candidates and permits(profile, SCALE_EXPANSION)
        return (base | scaled_graph(spec.name, allow_expansion=expansion) |
                range_graph(spec.name)).optimize()
    if spec.name == "ordinal" and profile is not ReadingProfile.LEGACY:
        return extended_written_ordinal_graph(candidates=candidates)
    if spec.name == "measure" and not permits(profile, MEASURE_SEPARATOR):
        return (measure_composite_graph() | composite_scale_range_graph("measure")).optimize()
    if spec.name in ("abbreviation", "letters", "symbol") and profile is not ReadingProfile.LEGACY:
        return lexical_extended_graph(spec.name.upper(), candidates=candidates)
    if spec.name == "date" and profile is not ReadingProfile.LEGACY:
        return date_extended_graph()
    if spec.name == "time" and profile is not ReadingProfile.LEGACY:
        return time_extended_graph()
    if spec.name == "duration" and profile is not ReadingProfile.LEGACY:
        return (duration_extended_graph() | composite_scale_range_graph("duration")).optimize()
    return (spec.candidates or spec.default)() if candidates else spec.default()


def _numeric_taggers(raw=False, name=None, domain=None, profile=ReadingProfile.LEGACY):
    graphs = []
    for spec in GRAMMARS:
        if name is not None and spec.name != name:
            continue
        graph = grammar_relation(spec, profile)
        if domain is not None:
            graph = pynini.compose(domain, graph).optimize()
        if raw:
            graph = pynini.project(graph, "input").optimize()
        tagger = GraphFst(name=spec.name, kind="classify", deterministic=True)
        graphs.append(tagger.add_tokens(field(spec.field_name, graph)))
    return pynini.union(*graphs).optimize()


@lru_cache(maxsize=2)
def _raw_numeric_taggers(profile):
    return _numeric_taggers(raw=True, profile=profile)


def numeric_taggers(raw=False, name=None, domain=None, profile=ReadingProfile.LEGACY, format_locale=None):
    profile = resolve_profile(profile)
    if format_locale is not None:
        if not raw or profile is ReadingProfile.LEGACY:
            raise ValueError("Explicit format locale requires nonlegacy raw classification")
    if raw and name is None and domain is None:
        base = _raw_numeric_taggers(profile).copy()
    else:
        base = _numeric_taggers(raw=raw, name=name, domain=domain, profile=profile)
    if format_locale is None:
        return base
    if name in (None, "date"):
        localized = pynini.project(localized_date_relation(format_locale).copy(), "input").optimize()
        if domain is not None:
            localized = pynini.intersect(domain, localized).optimize()
        tagger = GraphFst(name="date", kind="classify", deterministic=True)
        base |= tagger.add_tokens(field("localized", localized))
    if format_locale in ENGLISH:
        for kind in ("cardinal", "decimal", "ordinal"):
            if name not in (None, kind):
                continue
            localized = localized_number_relation(kind, format_locale).copy()
            if domain is not None:
                localized = pynini.intersect(domain, localized).optimize()
            tagger = GraphFst(name=kind, kind="classify", deterministic=True)
            # Explicit numeric notation wins over the default locale's
            # competing whole-span class, not over a complete compound.
            base |= pynutil.add_weight(tagger.add_tokens(field("localized", localized)), -0.1)
    return base.optimize()


def numeric_verbalizers(candidates=False, profile=ReadingProfile.LEGACY):
    graphs = []
    spoken = pynini.closure(NEMO_CHAR - '"', 1)
    for spec in GRAMMARS:
        if candidates:
            graph = grammar_relation(spec, profile, candidates=True)
        else:
            # Deterministic classifier has already verbalized the value.
            graph = spoken
        verbalizer = GraphFst(name=spec.name, kind="verbalize", deterministic=True)
        graphs.append(verbalizer.delete_tokens(read_field(spec.field_name, graph)))
    if candidates and resolve_profile(profile) is not ReadingProfile.LEGACY:
        for kind in ("date", "ordinal"):
            tagger = GraphFst(name=kind, kind="verbalize", deterministic=True)
            graphs.append(tagger.delete_tokens(read_field("prepared", spoken)))
    # Avoid global determinization of the multi-output relation.
    return pynini.union(*graphs)
