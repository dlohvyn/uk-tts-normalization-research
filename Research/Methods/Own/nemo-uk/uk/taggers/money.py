"""Currency amounts with major/minor units; no rounding or FX conversion."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from .quantity import (SPACE, SIGN_WORD, DELETE_GAP, alias_acceptor,
                       minor_to_canonical_graph, noun_forms, read_rows,
                       unsigned_quantity_graph)


@lru_cache(maxsize=1)
def currency_rows():
    rows = read_rows("currencies.tsv")
    for column in ("prefix", "suffix"):
        aliases = [a for row in rows for a in row[column].split("|") if a]
        if len(aliases) != len(set(aliases)):
            raise ValueError(f"Duplicate currency {column}")
    return rows


def _amount(row):
    major = unsigned_quantity_graph(noun_forms(row, "major_"))
    minor = pynini.compose(minor_to_canonical_graph(),
                          unsigned_quantity_graph(noun_forms(row, "minor_")))
    decimals = pynutil.delete(",") + SPACE + minor
    return (SIGN_WORD + major + pynini.closure(decimals, 0, 1)).optimize()


@lru_cache(maxsize=1)
def _build():
    graphs = []
    for row in currency_rows():
        amount = _amount(row)
        for position in ("prefix", "suffix"):
            aliases = [a for a in row[position].split("|") if a]
            if not aliases:
                continue
            marker = pynutil.delete(alias_acceptor(aliases))
            if position == "prefix":
                graphs.append(marker + DELETE_GAP + amount)
            else:
                graphs.append(amount + DELETE_GAP + marker)
    return pynini.union(*graphs).optimize()


def money_graph():
    return _build().copy()
