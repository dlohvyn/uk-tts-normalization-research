"""Compact unsigned ranges; each bound retains its numeric representation."""
from functools import lru_cache
import pynini

from .cardinal import integer_format_graph, unsigned_integer_graph
from .scales import (KINDS, unsigned_decimal, unsigned_fraction,
                     scaled_bound, scale_rows, scale_marker)

# En dash only: hyphen-minus is also used in identifiers and other notation.
RANGE_SEPARATOR = pynini.cross("–", " — ")


def _pairs(kind):
    if kind == "cardinal":
        return (("cardinal", "cardinal"),)
    if kind in ("decimal", "fraction"):
        return (("cardinal", kind), (kind, "cardinal"), (kind, kind))
    raise ValueError(f"Unknown range kind: {kind}")


@lru_cache(maxsize=3)
def _plain(kind):
    graphs = {"cardinal": pynini.compose(integer_format_graph(), unsigned_integer_graph()),
              "decimal": unsigned_decimal(), "fraction": unsigned_fraction()}
    branches = []
    for lower, upper in _pairs(kind):
        branches.append(graphs[lower] + RANGE_SEPARATOR + graphs[upper])
    return pynini.union(*branches).optimize()


@lru_cache(maxsize=3)
def _scaled(kind):
    branches = []
    for lower, upper in _pairs(kind):
        for row in scale_rows():
            branches.append(scaled_bound(lower, row) + RANGE_SEPARATOR +
                            scaled_bound(upper, row) + scale_marker(row))
    return pynini.union(*branches).optimize()


def scaled_range_graph(kind):
    """Shared-scale range only; reusable in complete quantities."""
    return _scaled(kind).copy()


@lru_cache(maxsize=3)
def _build(kind):
    return (_plain(kind) | _scaled(kind)).optimize()


def range_graph(kind):
    """No automatic prepositions, sorting, expansion or signed-range inference."""
    return _build(kind).copy()
