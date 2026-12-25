"""Shared Ukrainian scale relations and exact integral expansion.

All runtime transformations are WFST composition. Expansion is a separate
relation, not a replacement of the written numeric class.
"""
from functools import lru_cache
import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, HORIZONTAL
from .cardinal import NONZERO, integer_format_graph, unsigned_integer_graph
from .decimal import decimal_graph, MAX_PRECISION
from .fraction_extended import (extended_fraction_graph, _ordinary_surface,
                                _typographic_surface, VULGAR_EXTENDED)
from .quantity import (read_rows, noun_forms, unsigned_quantity_graph, SIGN_WORD,
                       SPACE, alias_acceptor)

# Explicit bounded denominator inventory; other fractions retain formal speech.
EXPANSION_DENOMINATORS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 16, 20, 25, 50, 100)
KINDS = ("cardinal", "decimal", "fraction")
UNSIGNED_FORMAT = integer_format_graph()
CANONICAL = (pynini.accep("0") | NONZERO + pynini.closure(DIGIT, 0, 11)).optimize()
DELETE_SEPARATOR = pynutil.delete(HORIZONTAL)


@lru_cache(maxsize=1)
def scale_rows():
    rows = read_rows("scales.tsv")
    if tuple(int(r["power"]) for r in rows) != (3, 6, 9, 12):
        raise ValueError("Unexpected scale inventory")
    aliases = [a for r in rows for a in r["aliases"].split("|")]
    if len(aliases) != len(set(aliases)):
        raise ValueError("Duplicate scale alias")
    return rows


def scale_marker(row):
    return DELETE_SEPARATOR + pynutil.delete(alias_acceptor(row["aliases"].split("|")))


def _unsigned(graph):
    # Remove explicit sign paths by intersecting with an unsigned input domain.
    from ..graph_utils import NEMO_CHAR, SIGN
    domain = (NEMO_CHAR - SIGN) + pynini.closure(NEMO_CHAR)
    return pynini.compose(domain, graph).optimize()


@lru_cache(maxsize=1)
def unsigned_fraction():
    return _unsigned(extended_fraction_graph())


@lru_cache(maxsize=1)
def unsigned_decimal():
    return _unsigned(decimal_graph(conjunction=False))


def scaled_bound(kind, row):
    """Unsigned numeric component and its scale noun, no marker consumption."""
    forms = noun_forms(row)
    if kind == "cardinal":
        return unsigned_quantity_graph(forms)
    if kind == "decimal":
        graph = unsigned_decimal()
    elif kind == "fraction":
        graph = unsigned_fraction()
    else:
        raise ValueError(f"Unknown scaled kind: {kind}")
    return (graph + SPACE + pynutil.insert(forms.fractional)).optimize()


@lru_cache(maxsize=3)
def _preserving(kind):
    return pynini.union(*(SIGN_WORD + scaled_bound(kind, row) + scale_marker(row)
                          for row in scale_rows())).optimize()


def _strip_zero():
    return (pynini.closure(pynutil.delete("0")) + NONZERO + pynini.closure(DIGIT) |
            pynini.closure(pynutil.delete("0"), 1) + pynutil.insert("0")).optimize()


def _bounded_canonical(graph):
    return pynini.compose(pynini.compose(graph, _strip_zero()), CANONICAL).optimize()


@lru_cache(maxsize=4)
def _decimal_shift(power):
    # RP-03: exclude fractional strings ending in zero. Only integral
    # results and the already supported precision are eligible.
    branches = []
    for width in range(1, min(power, MAX_PRECISION) + 1):
        tail = pynini.accep("") if width == 1 else pynini.closure(DIGIT, width - 1, width - 1)
        branches.append(UNSIGNED_FORMAT + pynutil.delete(",") + tail + NONZERO +
                        pynutil.insert("0" * (power - width)))
    return _bounded_canonical(pynini.union(*branches))


@lru_cache(maxsize=None)
def exact_division(divisor):
    """Decimal long-division WFST, one state per remainder.

    Final remainder must be zero. Outputs can contain leading zeros, removed
    by a separate canonicalization relation. No float or runtime arithmetic.
    """
    if type(divisor) is not int or divisor not in EXPANSION_DENOMINATORS:
        raise ValueError("Unsupported expansion denominator")
    graph = pynini.Fst()
    states = [graph.add_state() for _ in range(divisor)]
    graph.set_start(states[0])
    graph.set_final(states[0])
    one = pynini.Weight.one(graph.weight_type())
    for remainder in range(divisor):
        for digit in range(10):
            quotient, next_remainder = divmod(remainder * 10 + digit, divisor)
            graph.add_arc(states[remainder], pynini.Arc(
                ord(str(digit)), ord(str(quotient)), one, states[next_remainder]))
    return graph.optimize()


@lru_cache(maxsize=4)
def _fraction_shift(power):
    # Simple fractions only. Read the canonical numerator, append scale zeros,
    # delete the fixed denominator and require exact division.
    surface = (_ordinary_surface() | _typographic_surface() | VULGAR_EXTENDED).optimize()
    branches = []
    for denominator in EXPANSION_DENOMINATORS:
        shifted = CANONICAL + pynutil.insert("0" * power) + pynutil.delete("/" + str(denominator))
        branches.append(pynini.compose(shifted, exact_division(denominator)))
    canonical = _bounded_canonical(pynini.union(*branches))
    return pynini.compose(surface, canonical).optimize()


@lru_cache(maxsize=3)
def _expanded(kind):
    spoken = unsigned_integer_graph()
    branches = []
    for row in scale_rows():
        power = int(row["power"])
        if kind == "cardinal":
            canonical = _bounded_canonical(UNSIGNED_FORMAT + pynutil.insert("0" * power))
        elif kind == "decimal":
            canonical = _decimal_shift(power)
        elif kind == "fraction":
            canonical = _fraction_shift(power)
        else:
            raise ValueError(f"Unknown scaled kind: {kind}")
        branches.append(SIGN_WORD + pynini.compose(canonical, spoken) + scale_marker(row))
    return pynini.union(*branches).optimize()


def scaled_graph(kind, *, allow_expansion=False):
    if kind not in KINDS:
        raise ValueError(f"Unknown scaled kind: {kind}")
    graph = _preserving(kind).copy()
    if not allow_expansion:
        return graph
    return (graph | pynutil.add_weight(_expanded(kind), 1.0)).optimize()


def scale_surface():
    """Marker shape for lexical guards, including malformed quantities."""
    return HORIZONTAL + alias_acceptor([a for row in scale_rows()
                                       for a in row["aliases"].split("|")])
