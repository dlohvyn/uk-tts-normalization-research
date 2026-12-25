"""Structure-preserving common and mixed fraction WFSTs (strict profiles).

Unicode forms are mapped at their known component boundaries, never by
normalizing the whole string with NFKC.
"""
from functools import lru_cache
from itertools import product

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, literal_union, GROUP_SEPARATORS
from .cardinal import NONZERO, agreement_domains, lexicon, unsigned_integer_graph
from .fraction import NUMERATOR, VULGAR
from .ordinal import ordinal_graph

SPACE = pynutil.insert(" ")
SIGN_WORD = pynini.closure(lexicon("signs") + SPACE, 0, 1)
MAX_DENOMINATOR_DIGITS = 4
# Bounded comparator, deliberately smaller than the simple fraction domain.
MAX_MIXED_FRACTION_DIGITS = 3
MIXED_SEPARATOR = literal_union((*GROUP_SEPARATORS, "\u2060"))
SUPERSCRIPT = "⁰¹²³⁴⁵⁶⁷⁸⁹"
SUBSCRIPT = "₀₁₂₃₄₅₆₇₈₉"
VULGAR_EXTENDED = (VULGAR | pynini.cross("↉", "0/3")).optimize()


def _digits(length):
    # Pynini upper=0 means unbounded repetition.
    return pynini.accep("") if length == 0 else pynini.closure(DIGIT, length, length)


def _positive(length):
    return NONZERO + _digits(length - 1)


@lru_cache(maxsize=1)
def proper_pair_domain():
    """Canonical n/d with 0 < n < d, up to the mixed component limit.

    Compare digit counts and the first differing digit, with equal-prefix
    constraints. Enumerate bounded prefixes and digit transitions, not the
    Cartesian product of numerator and denominator values.
    """
    branches = []
    for width in range(1, MAX_MIXED_FRACTION_DIGITS + 1):
        for longer in range(width + 1, MAX_MIXED_FRACTION_DIGITS + 1):
            branches.append(_positive(width) + "/" + _positive(longer))
        for pos in range(width):
            prefixes = ("",) if pos == 0 else (
                a + "".join(tail) for a in "123456789"
                for tail in product("0123456789", repeat=pos - 1))
            tail = _digits(width - pos - 1)
            for prefix in prefixes:
                for digit in range(1 if pos == 0 else 0, 9):
                    larger = pynini.union(*(str(i) for i in range(digit + 1, 10)))
                    branches.append(prefix + str(digit) + tail + "/" +
                                    prefix + larger + tail)
    return pynini.union(*branches).optimize()


def _ordinary_surface():
    return NUMERATOR + pynini.cross("⁄", "/") + pynini.closure(DIGIT, 1) | (
        NUMERATOR + "/" + pynini.closure(DIGIT, 1))


def _typographic_surface():
    sup = pynini.string_map(list(zip(SUPERSCRIPT, "0123456789")))
    sub = pynini.string_map(list(zip(SUBSCRIPT, "0123456789")))
    return (pynini.closure(sup, 1, 12) + pynini.cross("⁄", "/") +
            pynini.closure(sub, 1, MAX_DENOMINATOR_DIGITS)).optimize()


@lru_cache(maxsize=1)
def _canonical_fraction():
    cardinal = pynini.compose(NUMERATOR, unsigned_integer_graph(gender="f"))
    one, few, many = agreement_domains()
    den = NONZERO + pynini.closure(DIGIT, 0, MAX_DENOMINATOR_DIGITS - 1)
    singular = pynini.compose(den, ordinal_graph("f_nom"))
    plural = pynini.compose(den, ordinal_graph("pl_gen"))
    sep = pynutil.delete("/") + SPACE
    return (pynini.compose(one, cardinal) + sep + singular |
            pynini.compose((few | many).optimize(), cardinal) + sep + plural).optimize()


@lru_cache(maxsize=1)
def _build():
    ordinary = _ordinary_surface()
    typographic = _typographic_surface()
    special = (VULGAR_EXTENDED | typographic).optimize()
    canonical = _canonical_fraction()
    simple = pynini.compose((ordinary | special).optimize(), canonical)

    # Mixed whole part is a canonical positive integer; only its last
    # cardinal component determines ціла/цілих.
    integer = NONZERO + pynini.closure(DIGIT, 0, 11)
    cardinal = pynini.compose(integer, unsigned_integer_graph(gender="f"))
    one, few, many = agreement_domains()
    whole = (pynini.compose(one, cardinal) + pynutil.insert(" ціла ") |
             pynini.compose((few | many).optimize(), cardinal) +
             pynutil.insert(" цілих ")).optimize()
    proper = pynini.compose(proper_pair_domain(), canonical)
    # Ordinary fractions require an explicit separator. Distinct Unicode
    # glyphs make the compact whole/fraction boundary unambiguous.
    mixed_tail = (pynutil.delete(MIXED_SEPARATOR) + ordinary |
                  pynini.closure(pynutil.delete(MIXED_SEPARATOR), 0, 1) +
                  special).optimize()
    mixed = whole + pynini.compose(mixed_tail, proper)
    return (SIGN_WORD + (simple | mixed)).optimize()


def extended_fraction_graph():
    """Simple or mixed FRACTION in nominative, formal reading."""
    return _build().copy()


def fraction_like_surface():
    """Broad lexical shape for guards, not a semantic recognition graph."""
    digits = pynini.closure(DIGIT, 1)
    vulgar = literal_union("½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅐⅛⅜⅝⅞⅑⅒↉")
    typographic = (pynini.closure(literal_union(SUPERSCRIPT), 1) + "⁄" +
                   pynini.closure(literal_union(SUBSCRIPT), 1))
    ordinary = digits + literal_union("/⁄") + digits
    sep = pynini.closure(MIXED_SEPARATOR, 1)
    return (ordinary | vulgar | typographic |
            digits + sep + ordinary |
            digits + pynini.closure(sep, 0, 1) + (vulgar | typographic)).optimize()
