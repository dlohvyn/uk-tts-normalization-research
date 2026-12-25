"""Explicit input-format relations for standalone numbers.

The transducers preserve digit strings and signs. English separators
are enabled only when en-GB/en-US is explicitly supplied.
"""
from functools import lru_cache
import pynini
from pynini.lib import pynutil, rewrite

from ..graph_utils import DIGIT, SIGN, HORIZONTAL
from .cardinal import NONZERO
from .cardinal_extended import integer_surface, extended_cardinal_graph
from .ordinal_extended import extended_ordinal_graph, extended_written_ordinal_graph
from .decimal import decimal_graph, decimal_candidate_graph, MAX_PRECISION
from .calendar_periods import roman_number_graph

LOCALES = ("uk-UA", "en-GB", "en-US")
ENGLISH = ("en-GB", "en-US")
SIGNS = pynini.closure(SIGN, 0, 1)


@lru_cache(maxsize=1)
def _english_ordinal():
    # Correct suffix is a function of the final one/two canonical digits.
    positive = NONZERO + pynini.closure(DIGIT, 0, 11)
    suffixes = []
    special = pynini.closure(DIGIT) + pynini.union("11", "12", "13")
    used = []
    for last, ending in (("1", "st"), ("2", "nd"), ("3", "rd")):
        domain = pynini.intersect(positive, (pynini.closure(DIGIT) + last) - special).optimize()
        used.append(domain)
        suffixes.append(domain + pynutil.delete(ending))
    other = positive - pynini.union(*used).optimize()
    suffixes.append(other + pynutil.delete("th"))
    surface = integer_surface(12, (",",)) + pynini.union("st", "nd", "rd", "th")
    return pynini.compose(surface, pynini.union(*suffixes)).optimize()


@lru_cache(maxsize=3)
def _english_canonicalizer(kind):
    if kind == "cardinal":
        # Only grouped written inputs need extra sentence recognition;
        # explicit API additionally accepts ungrouped canonical digits.
        return (SIGNS + integer_surface(15, (",",))).optimize()
    if kind == "decimal":
        return (SIGNS + integer_surface(12, (",",)) + pynini.cross(".", ",") +
                pynini.closure(DIGIT, 1, MAX_PRECISION)).optimize()
    if kind == "ordinal":
        return _english_ordinal().copy()
    raise ValueError("Unsupported localized number class")


def locale_canonicalizer(kind, locale):
    if locale not in ENGLISH:
        raise ValueError("English numeric canonicalization needs explicit en-GB/en-US")
    return _english_canonicalizer(kind).copy()


@lru_cache(maxsize=3)
def _localized_number_relation(kind):
    canonical = _english_canonicalizer(kind).copy()
    if kind == "cardinal":
        canonical = pynini.compose(SIGNS + NONZERO + pynini.closure(DIGIT, 0, 2) +
            pynini.closure("," + pynini.closure(DIGIT, 3, 3), 1, 4), canonical)
        spoken = extended_cardinal_graph()
    elif kind == "decimal":
        spoken = decimal_graph()
    else:
        spoken = extended_ordinal_graph()
    # Recognition requires the target grammatical domain, not shape alone.
    return pynini.project(pynini.compose(canonical, spoken), "input").optimize()


def localized_number_relation(kind, locale):
    if locale not in ENGLISH:
        raise ValueError("English numeric recognition needs explicit en-GB/en-US")
    return _localized_number_relation(kind).copy()


def canonicalize_localized_number(raw, kind, locale):
    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)),
                                   locale_canonicalizer(kind, locale))


@lru_cache(maxsize=12)
def _explicit(kind, locale, form, roman, candidates):
    if kind == "cardinal":
        graph = extended_cardinal_graph()
    elif kind == "decimal":
        graph = decimal_candidate_graph() if candidates else decimal_graph()
    elif kind == "ordinal":
        graph = extended_ordinal_graph(form)
    else:
        raise ValueError("Explicit class must be cardinal, decimal or ordinal")
    if roman:
        if kind == "decimal":
            raise ValueError("Roman decimals are not supported")
        return pynini.compose(roman_number_graph(3999), graph).optimize()
    if locale in ENGLISH:
        return pynini.compose(locale_canonicalizer(kind, locale), graph).optimize()
    if locale != "uk-UA":
        raise ValueError("Unsupported format locale")
    return graph


def read_number(raw, *, kind, format_locale="uk-UA", form="m_nom", roman=False):
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    if format_locale not in LOCALES:
        raise ValueError("Unsupported format locale")
    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)),
                                   _explicit(kind, format_locale, form, roman, False))


@lru_cache(maxsize=1)
def english_numeric_guard():
    """Protect unsupported separator-bearing compounds under English locale.

    This deliberately does not parse complete English MONEY/MEASURE/DURATION.
    Valid localized standalone numbers cost less than this guard; ordinary
    Ukrainian defaults cannot reinterpret an explicitly English separator.
    """
    from .quantity import GAP, alias_acceptor
    from .money import currency_rows
    from .money_units import strict_aliases, minor_aliases
    from .measure_composite import extended_measure_rows, aliases
    from .duration_extended import extended_duration_rows
    from .scales import scale_rows
    digits = pynini.closure(DIGIT, 1)
    separated = SIGNS + (digits + pynini.closure("," + digits, 1) +
        pynini.closure("." + digits, 0, 1) | digits + "." + digits)
    measures = [a for row in extended_measure_rows() for a in aliases(row)]
    durations = [a for row in extended_duration_rows() for a in row["aliases"].split("|")]
    currencies = [a for row in currency_rows() for a in strict_aliases(row, "suffix") + minor_aliases(row)]
    prefixes = [a for row in currency_rows() for a in strict_aliases(row, "prefix")] + ["$"]
    markers = [a for row in scale_rows() for a in row["aliases"].split("|")]
    suffix = alias_acceptor(measures + durations + currencies + markers + ["$", "k", "K", "m", "M", "bn", "B"])
    compound = separated + GAP + suffix | alias_acceptor(prefixes) + GAP + separated
    # Also protect a complete malformed/unsupported grouped numeric span.
    return (separated | compound).optimize()
