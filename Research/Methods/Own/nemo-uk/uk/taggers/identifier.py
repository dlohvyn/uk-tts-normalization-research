"""Finite-state identifier readings for opt-in sentence classification.

Letter names come from the existing alphabet registry. Digits are preserved
individually except in a numbered model with a suffix, where a long number
can be read as a cardinal. No runtime text rewriting is used.
"""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, HORIZONTAL
from .cardinal import NONZERO, unsigned_integer_graph
from .digit import digit_graph
from .lexical_registry import mapping, rows
from .money import currency_rows


@lru_cache(maxsize=4)
def _letter(script, case):
    pairs = [(row["letter"], row["spoken"]) for row in rows("alphabet.tsv")
             if row["script"] == script]
    if case == "upper":
        return mapping(pairs)
    if case == "lower":
        return mapping((letter.lower(), spoken) for letter, spoken in pairs)
    return (mapping(pairs) | mapping((letter.lower(), spoken)
                                     for letter, spoken in pairs)).optimize()


def _spell(atom, minimum, maximum):
    if minimum == maximum == 1:
        return atom.copy()
    return (atom + pynini.closure(pynutil.insert(" ") + atom,
                                  minimum - 1, maximum - 1)).optimize()


@lru_cache(maxsize=1)
def _pieces():
    upper = _letter("latin", "upper")
    any_latin = _letter("latin", "any")
    lower = _letter("latin", "lower")
    # Currency codes belong to the money grammar, including before a number.
    currency_codes = pynini.union(*(row["id"] for row in currency_rows()))
    initials = (pynini.closure(pynini.union(*"ABCDEFGHIJKLMNOPQRSTUVWXYZ"), 2, 8)
                - currency_codes).optimize()
    prefix = pynini.compose(initials, _spell(upper, 2, 8)).optimize()
    suffix = (_spell(upper, 1, 3) |
              upper + pynutil.insert(" ") + _spell(lower, 1, 2)).optimize()
    digits = digit_graph()
    gap = pynini.cross(HORIZONTAL, " ")
    hyphen = pynini.cross("-", " дефіс ")
    dot = pynini.cross(".", " крапка ")
    grouped = (digits + pynini.closure(hyphen + digits, 1, 7)).optimize()
    number_domain = pynini.compose(NONZERO + pynini.closure(DIGIT, 3, 11),
                                   unsigned_integer_graph()).optimize()
    return upper, any_latin, prefix, suffix, digits, gap, hyphen, dot, grouped, number_domain


@lru_cache(maxsize=1)
def _version_body():
    _, _, _, _, digits, _, _, dot, _, _ = _pieces()
    return (digits + pynini.closure(dot + digits, 1, 3)).optimize()


@lru_cache(maxsize=1)
def bare_version_graph():
    """Unprefixed versions have at most three components, excluding IPv4."""
    _, _, _, _, digits, _, _, dot, _, _ = _pieces()
    return (digits + dot + digits + pynini.closure(dot + digits, 0, 1)).optimize()


@lru_cache(maxsize=1)
def spaced_identifier_graph():
    _, _, prefix, suffix, digits, gap, _, _, grouped, number = _pieces()
    # A suffix distinguishes a model number from a standard or serial code.
    suffix_digits = digits + gap + suffix
    suffix_cardinal = number + gap + suffix
    long_with_suffix = (suffix_cardinal | pynutil.add_weight(suffix_digits, .3)).optimize()
    without_suffix = (digits | pynutil.add_weight(number, .4)).optimize()
    return (prefix + gap + (long_with_suffix | without_suffix | grouped)).optimize()


@lru_cache(maxsize=1)
def strong_identifier_graph():
    upper, _, prefix, _, digits, gap, hyphen, _, _, _ = _pieces()
    compact = prefix + hyphen + (digits | _spell(upper, 1, 3))
    version = (mapping((("v", "ві"), ("V", "ві"))) + pynutil.insert(" ") + _version_body())
    # Bare three-letter prefixes also name currencies. Recognize the
    # conventional standards designators here and require context for others.
    capital = pynini.union(*"ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    lower = pynini.union(*"abcdefghijklmnopqrstuvwxyz")
    initial = pynini.closure(capital, 2, 8)
    suffix = pynini.closure(capital, 1, 3) | capital + pynini.closure(lower, 1, 2)
    standards = pynini.union("ISO", "IEC", "ISBN", "ISSN", "ISNI")
    number = pynini.closure(DIGIT, 1, 32)
    model = initial + HORIZONTAL + pynini.closure(DIGIT, 1, 12) + HORIZONTAL + suffix
    standard = (standards + HORIZONTAL + number +
                pynini.closure("-" + number, 0, 7))
    spaced = pynini.compose(model | standard, spaced_identifier_graph()).optimize()
    # A numeric part followed by a hyphen and capital Cyrillic letter is
    # distinctive from dates, ordinary numbers and hyphenated ranges.
    short_digits = pynini.compose(pynini.closure(DIGIT, 1, 4), digits).optimize()
    numbered_part = short_digits + hyphen + _spell(_letter("uk", "upper"), 1, 3)
    return (compact | version | spaced | numbered_part).optimize()


@lru_cache(maxsize=1)
def contextual_identifier_graph():
    upper, _, prefix, _, digits, _, hyphen, _, grouped, _ = _pieces()
    single_prefix = upper + hyphen + (digits | _spell(upper, 1, 3))
    digit_letter = digits + hyphen + _spell(_letter("uk", "upper"), 1, 3)
    attached = prefix + pynutil.insert(" ") + digits
    return (digits | grouped | bare_version_graph() | spaced_identifier_graph() | attached |
            single_prefix | digit_letter).optimize()


@lru_cache(maxsize=1)
def identifier_graph():
    """All readings permitted for an already classified identifier token."""
    return (strong_identifier_graph() | contextual_identifier_graph()).optimize()
