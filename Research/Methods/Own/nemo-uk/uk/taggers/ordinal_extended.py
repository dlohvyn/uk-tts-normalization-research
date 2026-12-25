"""Grouped and large ordinal morphology using the existing triad grammars.

Scale compounds use a bounded compositional coefficient inventory. This
does not infer the class of bare numbers or Roman numerals.
"""
from functools import lru_cache
import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, NEMO_CHAR
from .cardinal import NONZERO, triad_graphs, unsigned_integer_graph
from .cardinal_extended import integer_surface
from .ordinal import _compose, _resources, suffix, HYPHENS, SPACE
from .quantity import alias_acceptor
from .ranges import RANGE_SEPARATOR

STEMS = {1: "тисячн", 2: "мільйонн", 3: "мільярдн"}
HYPHEN = alias_acceptor(HYPHENS)
SUFFIX_SURFACE = HYPHEN + pynini.closure(NEMO_CHAR, 1, 3)


@lru_cache(maxsize=1)
def coefficient_graph():
    # The one coefficient of an exact magnitude is implicit. Other
    # coefficients use genitive components joined into a single word.
    # Terminal 1 outside the standalone one is deferred (compound form).
    gen, _ = triad_graphs(case="gen", gender="m")
    domain = pynini.project(gen.copy(), "input")
    ending_one = pynini.closure(DIGIT) + "1"
    eleven = pynini.closure(DIGIT) + "11"
    domain = domain - ((ending_one - eleven).optimize())
    no_space = pynini.closure((NEMO_CHAR - " ") | pynutil.delete(" "))
    return (pynutil.delete("1") | pynini.compose(pynini.compose(domain, gen), no_space)).optimize()


def _ending_graph(stem, form, candidates, full_word=False):
    _, forms = _resources()
    if form is not None:
        forms = [r for r in forms if r["form"] == form]
        if not forms:
            raise ValueError(f"Unsupported ordinal form: {form}")
    mappings = {}
    for row in forms:
        ending = row["hard"]
        raw_suffix = stem + ending if full_word else suffix(stem + ending)
        surfaces = [""] if form is not None and not full_word else [
            h + raw_suffix for h in HYPHENS]
        for raw in surfaces:
            words = mappings.setdefault(raw, [])
            if stem + ending not in words:
                words.append(stem + ending)
    primary = pynini.string_map([(raw, words[0]) for raw, words in mappings.items()])
    alternatives = [(raw, word) for raw, words in mappings.items() for word in words[1:]]
    if candidates and alternatives:
        primary |= pynutil.add_weight(pynini.string_map(alternatives), 1.0)
    return primary.optimize()


def _width(low, high):
    if low == high == 1:
        return NONZERO.copy()
    return NONZERO + pynini.closure(DIGIT, low - 1, high - 1)


def _tail(level, form, candidates):
    ending = pynini.accep("") if form is not None else SUFFIX_SURFACE
    if level == 0:
        return pynini.compose(_width(1, 3) + ending, _compose(form, candidates)).optimize()
    return (coefficient_graph() + pynutil.delete("0" * (level * 3)) +
            _ending_graph(STEMS[level], form, candidates)).optimize()


@lru_cache(maxsize=28)
def _bare_or_written(form, candidates):
    ending = pynini.accep("") if form is not None else SUFFIX_SURFACE
    base = _compose(form, candidates)
    branches = []
    unpad = (pynutil.delete("00") + NONZERO |
             pynutil.delete("0") + NONZERO + DIGIT | NONZERO + DIGIT + DIGIT)
    for level in range(4):
        tail = _tail(level, form, candidates)
        branches.append(tail)
        remaining = 12 - 3 * (level + 1)
        if remaining:
            prefix = pynini.compose(_width(1, remaining) +
                pynutil.insert("0" * (3 * (level + 1))), unsigned_integer_graph())
            padded_tail = pynini.compose(unpad + "0" * (3 * level) + ending, tail)
            branches.append(prefix + SPACE + padded_tail)
    extended = pynini.union(*branches).optimize()
    # Preserve all already validated small written/explicit ordinal defaults,
    # even when their compound-form resource differs from the new builder.
    small = pynini.project(base.copy(), "input").optimize()
    extra = pynini.compose(pynini.project(extended.copy(), "input") - small, extended)
    canonical = (base | extra).optimize()
    return pynini.compose(integer_surface(12) + ending, canonical).optimize()


def extended_ordinal_graph(form="m_nom"):
    return _bare_or_written(form, False).copy()


@lru_cache(maxsize=2)
def _written(candidates):
    base = _bare_or_written(None, candidates)
    compounds = [coefficient_graph() + _ending_graph(stem, None, candidates, full_word=True)
                 for stem in STEMS.values()]
    # Written suffix on each endpoint; shared suffix and bare ranges
    # require contextual interpretation and are not inferred automatically.
    return (base | pynini.union(*compounds) | base + RANGE_SEPARATOR + base).optimize()


def extended_written_ordinal_graph(candidates=False):
    return _written(candidates).copy()


def explicit_ordinal_range_graph(form="m_nom", roman=False):
    from .calendar_periods import roman_number_graph
    bound = extended_ordinal_graph(form)
    if roman:
        bound = pynini.compose(roman_number_graph(3999), bound)
    return (bound + RANGE_SEPARATOR + bound).optimize()
