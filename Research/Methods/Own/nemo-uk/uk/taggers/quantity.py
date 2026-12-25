"""Shared WFST primitives for quantities and noun agreement."""
import csv
from dataclasses import dataclass
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, ROOT, HORIZONTAL
from .cardinal import (NONZERO, agreement_domains, integer_format_graph,
                       unsigned_integer_graph, lexicon)

SPACE = pynutil.insert(" ")
GAP = pynini.closure(HORIZONTAL, 0, 1)
DELETE_GAP = pynutil.delete(GAP)
SIGN_WORD = pynini.closure(lexicon("signs") + SPACE, 0, 1)


@dataclass(frozen=True)
class NounForms:
    gender: str
    one: str
    few: str
    many: str
    fractional: str

    def __post_init__(self):
        if self.gender not in ("m", "f", "n") or not all(
                (self.one, self.few, self.many, self.fractional)):
            raise ValueError("Invalid quantity noun forms")


@lru_cache(maxsize=None)
def read_rows(filename):
    path = ROOT / "data" / "numbers" / filename
    with path.open(encoding="utf-8", newline="") as stream:
        return tuple(csv.DictReader(stream, delimiter="\t"))


def noun_forms(row, prefix=""):
    return NounForms(*(row[prefix + key] for key in
                       ("gender", "one", "few", "many", "fractional")))


@lru_cache(maxsize=3)
def _cardinal_by_agreement(gender):
    cardinal = unsigned_integer_graph(gender=gender)
    return tuple(pynini.compose(domain, cardinal).optimize()
                 for domain in agreement_domains())


@lru_cache(maxsize=64)
def _unsigned_quantity_graph(forms):
    """Canonical or consistently grouped unsigned integer + spoken noun.

    Agreement is evaluated on the canonical input, not the written spacing
    or generated word string. The unit's gender controls the final triad.
    """
    alternatives = []
    for graph, noun in zip(_cardinal_by_agreement(forms.gender),
                           (forms.one, forms.few, forms.many)):
        alternatives.append(graph + SPACE + pynutil.insert(noun))
    return pynini.compose(integer_format_graph(),
                          pynini.union(*alternatives)).optimize()


def unsigned_quantity_graph(forms):
    """Reuse compiled noun-agreement relations; callers get private copies."""
    return _unsigned_quantity_graph(forms).copy()


def minor_to_canonical_graph():
    """Map one/two decimal digits to a canonical two-place minor amount."""
    padded = DIGIT + pynutil.insert("0") | DIGIT + DIGIT
    canonicalize = (pynini.cross("00", "0") |
                    pynutil.delete("0") + NONZERO | NONZERO + DIGIT)
    return pynini.compose(padded, canonicalize).optimize()


def alias_acceptor(aliases):
    return pynini.union(*(pynini.accep(pynini.escape(a)) for a in aliases)).optimize()
