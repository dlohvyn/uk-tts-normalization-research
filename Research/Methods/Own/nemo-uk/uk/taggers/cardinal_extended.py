"""Extended standalone CARDINAL magnitude; legacy and quantity domains unchanged."""
from functools import lru_cache
import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, GROUP_SEPARATORS
from .cardinal import (NONZERO, SPACE, triad_graphs, agreement_domains,
                       unsigned_integer_graph, magnitude_graph, validate_features,
                       lexicon, cardinal_graph)

TRILLION = {
    "nom": ("m", "трильйон", "трильйони", "трильйонів"),
    "acc": ("m", "трильйон", "трильйони", "трильйонів"),
    "gen": ("m", "трильйона", "трильйонів", "трильйонів"),
    "dat": ("m", "трильйону", "трильйонам", "трильйонам"),
    "ins": ("m", "трильйоном", "трильйонами", "трильйонами"),
    "loc": ("m", "трильйоні", "трильйонах", "трильйонах"),
}
MAX_DIGITS = 15


def integer_surface(max_digits=MAX_DIGITS, separators=GROUP_SEPARATORS):
    if max_digits not in (12, 15):
        raise ValueError("Unsupported integer magnitude limit")
    canonical = pynini.accep("0") | NONZERO + pynini.closure(DIGIT, 0, max_digits - 1)
    first = NONZERO + pynini.closure(DIGIT, 0, 2)
    triad = pynini.closure(DIGIT, 3, 3)
    return pynini.union(canonical, *(first + pynini.closure(
        pynutil.delete(sep) + triad, 1, max_digits // 3 - 1)
        for sep in separators)).optimize()


@lru_cache(maxsize=21)
def _large(case, gender, animacy):
    validate_features(case, gender, animacy)
    head = magnitude_graph(4, False, {"m": triad_graphs(case=case, gender="m")},
                           agreement_domains(), {4: TRILLION[case]})
    twelve = pynini.closure(DIGIT, 12, 12)
    nonzero_tail = pynini.compose(twelve,
        pynini.closure(pynutil.delete("0"), 0, 11) + NONZERO + pynini.closure(DIGIT))
    tail = pynutil.delete("0" * 12) | SPACE + pynini.compose(
        nonzero_tail, unsigned_integer_graph(case, gender, animacy))
    value = pynini.compose(integer_surface(), head + tail)
    sign = pynini.closure(lexicon("signs") + SPACE, 0, 1)
    return (sign + value).optimize()


def large_cardinal_graph(case="nom", gender="m", animacy="inanimate"):
    """13..15 digit standalone relation; disjoint from original CARDINAL."""
    return _large(case, gender, animacy).copy()


@lru_cache(maxsize=21)
def _extended(case, gender, animacy):
    return (cardinal_graph(case, gender, animacy) |
            large_cardinal_graph(case, gender, animacy)).optimize()


def extended_cardinal_graph(case="nom", gender="m", animacy="inanimate"):
    return _extended(case, gender, animacy).copy()
