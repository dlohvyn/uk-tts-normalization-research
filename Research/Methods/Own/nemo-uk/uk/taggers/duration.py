"""Ordered elapsed-time quantities, without conversion or carry."""
from functools import lru_cache
from itertools import combinations

import pynini
from pynini.lib import pynutil

from ..graph_utils import HORIZONTAL
from .quantity import (DELETE_GAP, alias_acceptor, noun_forms,
                       read_rows, unsigned_quantity_graph)


@lru_cache(maxsize=1)
def duration_rows():
    rows = read_rows("duration_units.tsv")
    aliases = [alias for row in rows for alias in row["aliases"].split("|")]
    if len(aliases) != len(set(aliases)):
        raise ValueError("Duplicate duration alias")
    if tuple(row["id"] for row in rows) != ("hour", "minute", "second"):
        raise ValueError("Duration units must be ordered hour/minute/second")
    return rows


@lru_cache(maxsize=1)
def _build():
    atoms = [
        unsigned_quantity_graph(noun_forms(row)) + DELETE_GAP +
        pynutil.delete(alias_acceptor(row["aliases"].split("|")))
        for row in duration_rows()
    ]
    separator = pynini.cross(HORIZONTAL, " ")
    graphs = []
    # At most one of each unit, in descending order. No value enumeration.
    for length in range(1, len(atoms) + 1):
        for parts in combinations(atoms, length):
            graph = parts[0]
            for part in parts[1:]:
                graph = graph + separator + part
            graphs.append(graph)
    return pynini.union(*graphs).optimize()


def duration_graph():
    return _build().copy()
