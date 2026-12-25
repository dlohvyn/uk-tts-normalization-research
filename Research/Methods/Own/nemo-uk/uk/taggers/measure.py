"""Measurement expressions: shared number graphs + unit lexicon."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from .decimal import decimal_graph, decimal_comma_graph
from .fraction import fraction_graph
from .fraction_extended import extended_fraction_graph
from .quantity import (SPACE, SIGN_WORD, DELETE_GAP, alias_acceptor,
                       noun_forms, read_rows, unsigned_quantity_graph)


@lru_cache(maxsize=1)
def unit_rows():
    rows = read_rows("measure_units.tsv")
    aliases = [a for row in rows for a in row["aliases"].split("|")]
    if not rows or len(aliases) != len(set(aliases)):
        raise ValueError("Duplicate or empty measurement lexicon")
    return rows


@lru_cache(maxsize=3)
def _build(candidates, extended=False):
    formal = decimal_graph()
    fractional = extended_fraction_graph() if extended else fraction_graph()
    if candidates:
        formal = formal | pynutil.add_weight(decimal_comma_graph(), 1.0)
    graphs = []
    for row in unit_rows():
        forms = noun_forms(row)
        integer = SIGN_WORD + unsigned_quantity_graph(forms)
        noninteger = ((formal | fractional) + SPACE +
                      pynutil.insert(forms.fractional))
        aliases = alias_acceptor(row["aliases"].split("|"))
        graphs.append((integer | noninteger) + DELETE_GAP +
                      pynutil.delete(aliases))
    return pynini.union(*graphs).optimize()


def measure_graph():
    return _build(False).copy()


def measure_candidate_graph():
    return _build(True).copy()


def measure_extended_graph():
    """Strict formal quantity readings including mixed fractions."""
    return _build(False, extended=True).copy()
