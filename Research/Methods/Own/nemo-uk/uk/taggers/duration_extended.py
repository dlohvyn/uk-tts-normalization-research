"""Explicit temporal quantities for nonlegacy profiles."""
from functools import lru_cache
import pynini
from pynini.lib import pynutil
from ..graph_utils import HORIZONTAL
from .quantity import (SPACE, DELETE_GAP, alias_acceptor, noun_forms,
                       read_rows, unsigned_quantity_graph)
from .scales import unsigned_decimal, unsigned_fraction

ORDER = ("year", "month", "week", "day", "hour", "minute", "second", "millisecond")
SUBORDINATE_MAX = {"minute": 59, "second": 59, "millisecond": 999}


@lru_cache(maxsize=1)
def extended_duration_rows():
    rows = read_rows("duration_units_extended.tsv")
    if tuple(r["id"] for r in rows) != ORDER:
        raise ValueError("Invalid duration registry order")
    aliases = [a for r in rows for a in r["aliases"].split("|")]
    if not all(aliases) or len(aliases) != len(set(aliases)):
        raise ValueError("Invalid duration aliases")
    return rows


def _bounded(graph, maximum):
    domain = pynini.union(*(str(n) for n in range(maximum + 1))).optimize()
    return pynini.compose(domain, graph).optimize()


@lru_cache(maxsize=1)
def _build():
    sep = pynini.cross(HORIZONTAL, " ")
    suffix = pynini.accep("")
    branches, fractional_suffixes = [], []
    # Factor the ordered optional suffix chain; no power-set enumeration.
    for row in reversed(extended_duration_rows()):
        forms = noun_forms(row)
        number = unsigned_quantity_graph(forms)
        marker = DELETE_GAP + pynutil.delete(alias_acceptor(row["aliases"].split("|")))
        atom = number + marker
        branches.append(atom + suffix)
        maximum = SUBORDINATE_MAX.get(row["id"])
        subordinate = atom if maximum is None else _bounded(number, maximum) + marker
        suffix = (pynini.closure(sep + subordinate, 0, 1) + suffix).optimize()
        fractional_suffixes.append(marker + SPACE + pynutil.insert(forms.fractional))
    # One common numeric relation before the suffix lexicon.
    fractional = (unsigned_decimal() | unsigned_fraction()).optimize()
    branches.append(fractional + pynini.union(*fractional_suffixes).optimize())
    return pynini.union(*branches).optimize()


def duration_extended_graph():
    return _build().copy()
