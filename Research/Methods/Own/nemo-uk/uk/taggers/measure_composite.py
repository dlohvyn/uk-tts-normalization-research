"""Nonlegacy MEASURE: factored unit relations and compatible pairs."""
from functools import lru_cache
import pynini
from pynini.lib import pynutil

from ..graph_utils import HORIZONTAL
from .measure import unit_rows
from .quantity import (SPACE, SIGN_WORD, DELETE_GAP, alias_acceptor, noun_forms,
                       read_rows, unsigned_quantity_graph, _cardinal_by_agreement)
from .cardinal import integer_format_graph
from .decimal import decimal_graph
from .fraction_extended import extended_fraction_graph
from .scales import _unsigned
from .ranges import RANGE_SEPARATOR

# Compatible pairs: upper unit, lower unit, exclusive subordinate bound.
PAIRS = (("m", "cm", 100), ("km", "m", 1000), ("kg", "g", 1000),
         ("l", "ml", 1000), ("foot", "inch", 12))
# Additional ranges are deliberately bounded to representative units first.
EXTRA_RANGE_IDS = frozenset(("dm", "km2", "ha", "cm3", "degree", "mps", "kph",
                             "mph", "kwh", "permille", "foot", "inch"))


@lru_cache(maxsize=1)
def extended_measure_rows():
    rows = unit_rows() + read_rows("measure_units_extended.tsv")
    ids = [r["id"] for r in rows]
    aliases = [a for r in rows for a in r["aliases"].split("|")]
    if len(ids) != len(set(ids)) or len(aliases) != len(set(aliases)):
        raise ValueError("Duplicate unit ID or alias")
    return rows


def aliases(row):
    # Accept selected full forms for simple units. Multiword compound
    # designations are limited to registered symbolic forms in this batch.
    return tuple(dict.fromkeys(row["aliases"].split("|") +
                  [row[k] for k in ("one", "few", "many", "fractional")
                   if " " not in row[k]]))


def _marker(row):
    return DELETE_GAP + pynutil.delete(alias_acceptor(aliases(row)))


def _suffix(row, field):
    return _marker(row) + SPACE + pynutil.insert(row[field])


def _integer(rows):
    branches = []
    for gender in ("m", "f", "n"):
        group = [r for r in rows if r["gender"] == gender]
        if not group:
            continue
        for relation, field in zip(_cardinal_by_agreement(gender), ("one", "few", "many")):
            numeric = pynini.compose(integer_format_graph(), relation).optimize()
            # Shared cardinal relation once per gender/agreement group.
            branches.append(numeric + pynini.union(*(_suffix(r, field) for r in group)).optimize())
    return (SIGN_WORD + pynini.union(*branches)).optimize()


def _unsigned_bound(row, fractional):
    return (unsigned_quantity_graph(noun_forms(row)) |
            fractional + SPACE + pynutil.insert(row["fractional"])).optimize()


@lru_cache(maxsize=1)
def _build():
    rows = extended_measure_rows()
    by_id = {r["id"]: r for r in rows}
    base_ids = {r["id"] for r in unit_rows()}
    fraction = (decimal_graph() | extended_fraction_graph()).optimize()
    unsigned_fraction = _unsigned(fraction)
    branches = [_integer(rows),
                fraction + pynini.union(*(_suffix(r, "fractional") for r in rows)).optimize()]
    sep = pynini.cross(HORIZONTAL, " ")
    for upper, lower, limit in PAIRS:
        a, b = by_id[upper], by_id[lower]
        major = unsigned_quantity_graph(noun_forms(a)) + _marker(a)
        domain = pynini.union(*(str(n) for n in range(limit))).optimize()
        minor = pynini.compose(domain, unsigned_quantity_graph(noun_forms(b))) + _marker(b)
        branches.append(SIGN_WORD + major + sep + minor)
    for row in rows:
        if row["id"] not in base_ids | EXTRA_RANGE_IDS:
            continue
        integer = unsigned_quantity_graph(noun_forms(row))
        # Keep the larger noninteger range relation bounded to selected
        # representative units; integer ranges cover the broader subset.
        bound = (_unsigned_bound(row, unsigned_fraction)
                 if row["id"] in ("kg", "m", "l", "kph", "m2", "percent") else integer)
        branches.append(bound + RANGE_SEPARATOR + bound + _marker(row))
        branches.append(bound + _marker(row) + RANGE_SEPARATOR + bound + _marker(row))
    return pynini.union(*branches).optimize()


def measure_composite_graph():
    return _build().copy()
