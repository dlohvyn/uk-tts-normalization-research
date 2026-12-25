"""Structure-preserving scaled quantities and compact integer ranges.

Reuse the numeric scale/range relations. The unit/currency noun after a
scale is genitive plural (invariant nouns remain invariant).
No expansion, arithmetic conversion or automatic range sorting.
"""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from .quantity import SPACE, DELETE_GAP, noun_forms, unsigned_quantity_graph, alias_acceptor
from .scales import KINDS, scaled_graph
from .ranges import RANGE_SEPARATOR, scaled_range_graph
from .measure import unit_rows
from .duration import duration_rows
from .money import currency_rows
from .money_policy import _strict_forms
from .money_units import strict_aliases


@lru_cache(maxsize=1)
def _scaled_structure():
    # Factor the common number relation before the entire suffix lexicon.
    return pynini.union(*(g for kind in KINDS
                         for g in (scaled_graph(kind), scaled_range_graph(kind)))).optimize()


def _suffix(aliases, spoken):
    return DELETE_GAP + pynutil.delete(alias_acceptor(aliases)) + SPACE + pynutil.insert(spoken)


def _integer_range(forms):
    bound = unsigned_quantity_graph(forms)
    return bound + RANGE_SEPARATOR + bound


def _quantity_entries(kind):
    if kind == "measure":
        # Percent and Celsius scales are not part of this initial domain.
        return [(row["aliases"].split("|"), noun_forms(row), (),
                 row["id"] not in ("percent", "celsius")) for row in unit_rows()]
    if kind == "duration":
        return [(row["aliases"].split("|"), noun_forms(row), (), True)
                for row in duration_rows()]
    if kind == "money":
        return [(strict_aliases(row, "suffix"),
                 _strict_forms(row)[0],
                 strict_aliases(row, "prefix"), True)
                for row in currency_rows()]
    raise ValueError(f"Unknown quantity class: {kind}")


@lru_cache(maxsize=3)
def _build(kind):
    ranges, scaled_suffixes, prefix_scales = [], [], []
    scaled = _scaled_structure()
    for aliases, forms, prefixes, allow_scale in _quantity_entries(kind):
        integer_range = _integer_range(forms)
        if aliases:
            ranges.append(integer_range + DELETE_GAP + pynutil.delete(alias_acceptor(aliases)))
            if allow_scale:
                scaled_suffixes.append(_suffix(aliases, forms.many))
        if prefixes:
            prefix = pynutil.delete(alias_acceptor(prefixes)) + DELETE_GAP
            ranges.append(prefix + integer_range)
            if allow_scale:
                prefix_scales.append(prefix + scaled + SPACE + pynutil.insert(forms.many))
    # Compose one common scaled relation with the suffix lexicon, rather
    # than duplicating it for every known unit.
    branches = ranges + prefix_scales
    if scaled_suffixes:
        branches.append(scaled + pynini.union(*scaled_suffixes).optimize())
    return pynini.union(*branches).optimize()


def composite_scale_range_graph(kind):
    return _build(kind).copy()
