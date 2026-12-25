"""Lexical safeguards for malformed recognized quantity expressions.

A valid complete quantity has cost 1; a protected expression costs 1.5.
Do not let a valid numeric suffix compete with a malformed grouped amount.
"""
from functools import lru_cache

import pynini

from ..graph_utils import (LEFT, RIGHT, DIGIT, SIGN, NUMERIC_CHUNK, HORIZONTAL,
                           SLASH_LIKE, VULGAR_LIKE, PROTECTED_NUMERIC_RUN)
from .quantity import GAP, alias_acceptor
from .measure import unit_rows
from .money import currency_rows
from .duration import duration_rows


@lru_cache(maxsize=1)
def protected_quantity_graph():
    measures = [a for row in unit_rows() for a in row["aliases"].split("|")]
    suffixes = [a for row in currency_rows() for a in row["suffix"].split("|") if a]
    prefixes = [a for row in currency_rows() for a in row["prefix"].split("|") if a]
    grouped = NUMERIC_CHUNK + pynini.closure(HORIZONTAL + NUMERIC_CHUNK)
    decimal = grouped + "," + pynini.closure(DIGIT, 1)
    fraction = (grouped + GAP + SLASH_LIKE + GAP + pynini.closure(DIGIT, 1))
    vulgar = pynini.closure(SIGN, 0, 1) + VULGAR_LIKE
    mixed = grouped + HORIZONTAL + (fraction | vulgar)
    number = (grouped | decimal | fraction | vulgar | mixed).optimize()
    suffix = number + GAP + alias_acceptor(measures + suffixes)
    prefix = alias_acceptor(prefixes) + GAP + (grouped | decimal)
    # Whole duration-like runs are protected if repeated/out-of-order units,
    # invalid quantities or unsupported decimal/fraction values occur.
    duration_aliases = [a for row in duration_rows() for a in row["aliases"].split("|")]
    component = number + GAP + alias_acceptor(duration_aliases)
    duration = component + pynini.closure(HORIZONTAL + component)
    # Defer not-yet-supported specialized scales, minor units and year markers.
    # They must not be split into an ordinary number and a lexical abbreviation.
    pending = number + GAP + alias_acceptor(["тис.", "млн", "млрд", "коп.", "р."])
    # A bounded binary operator expression belongs to a deferred domain,
    # not three independent Core transformations. Not a full math recognizer.
    operator = alias_acceptor(["+", "−", "-", "×", "÷", "=", "±"])
    math = number + HORIZONTAL + operator + HORIZONTAL + number
    return (PROTECTED_NUMERIC_RUN |
            LEFT + (suffix | prefix | duration | pending | math) + RIGHT).optimize()


@lru_cache(maxsize=1)
def extended_quantity_guard():
    """Preserve unsupported/malformed new fraction-shaped compounds as a unit."""
    from .fraction_extended import fraction_like_surface
    from .scales import scale_surface
    from .money_units import strict_aliases, minor_aliases
    from .duration_extended import extended_duration_rows
    from .date_extended import date_like_surface, english_date_like_surface
    from .calendar_periods import calendar_period_like_surface
    from .calendar_ranges import calendar_range_like_surface
    from .time_extended import clock_like_surface
    from .measure_composite import extended_measure_rows, aliases, PAIRS
    from .ordinal import HYPHENS
    from ..graph_utils import NEMO_CHAR
    fraction = pynini.closure(SIGN, 0, 1) + fraction_like_surface()
    # Also protect signed/malformed mixed forms with an internal sign or
    # multiple horizontal spaces, where the legacy guard already applies.
    measure_rows = extended_measure_rows()
    measure_aliases = [a for row in measure_rows for a in aliases(row)]
    suffixes = list(measure_aliases)
    suffixes += [a for row in currency_rows() for a in row["suffix"].split("|") if a]
    duration_aliases = [a for row in extended_duration_rows() for a in row["aliases"].split("|")]
    suffixes += duration_aliases
    suffixes += ["тис.", "млн", "млрд", "коп.", "р."]
    money_suffixes = [a for row in currency_rows() for a in strict_aliases(row, "suffix")]
    money_prefixes = [a for row in currency_rows() for a in strict_aliases(row, "prefix")]
    minor_markers = [a for row in currency_rows() for a in minor_aliases(row)]
    suffixes += money_suffixes + minor_markers
    prefixes = [a for row in currency_rows() for a in row["prefix"].split("|") if a]
    prefixes += money_prefixes
    suffix = fraction + GAP + alias_acceptor(suffixes)
    prefix = alias_acceptor(prefixes) + GAP + fraction
    # Keep complete unsupported scaled/range quantities intact. A recognized
    # complete grammar costs 1; guards cost 1.5, before any partial splitting.
    integer = NUMERIC_CHUNK + pynini.closure(HORIZONTAL + NUMERIC_CHUNK)
    decimal = integer + "," + pynini.closure(DIGIT, 1)
    number = (integer | decimal | fraction).optimize()
    scale = scale_surface()
    # Optional whitespace here is a protection domain, not accepted notation.
    dash = GAP + "–" + GAP
    range_like = number + dash + number
    extended = (number + scale | range_like + pynini.closure(scale, 0, 1)).optimize()
    compounds = (extended + GAP + alias_acceptor(suffixes) |
                 alias_acceptor(prefixes) + GAP + extended)
    # Different-scale endpoints and malformed/deferred range families.
    repeated = number + scale + dash + number + scale
    # Protect a complete noncanonical or incompatible major/minor pair.
    # A valid UAH pair has lower classifier cost than this guard.
    major = (number + GAP + alias_acceptor(money_suffixes) |
             alias_acceptor(money_prefixes) + GAP + number)
    ambiguous_minor = minor_markers + ["цент", "центи", "центів", "¢"]
    money_pair = major + HORIZONTAL + number + GAP + alias_acceptor(ambiguous_minor)
    duration_component = number + GAP + alias_acceptor(duration_aliases)
    duration_like = duration_component + pynini.closure(HORIZONTAL + duration_component)
    measure_by_id = {r["id"]: r for r in measure_rows}
    measure_pairs = []
    for upper, lower, _ in PAIRS:
        a = number + GAP + alias_acceptor(aliases(measure_by_id[upper]))
        b = number + GAP + alias_acceptor(aliases(measure_by_id[lower]))
        measure_pairs.extend((a + HORIZONTAL + b, b + HORIZONTAL + a))
    measure_component = number + GAP + alias_acceptor(measure_aliases)
    measure_like = (measure_component | measure_component + dash + measure_component |
                    pynini.union(*measure_pairs)).optimize()
    money_single = (number + GAP + alias_acceptor(money_suffixes + minor_markers) |
                    alias_acceptor(money_prefixes) + GAP + number)
    # Grouped ordinal-like suffixes must not be split into integer chunks.
    ordinal_like = integer + alias_acceptor(HYPHENS) + pynini.closure(NEMO_CHAR - " ", 1, 3)
    return (protected_quantity_graph() |
            LEFT + (ordinal_like | fraction | suffix | prefix | extended | compounds | repeated |
                    money_pair | money_single | duration_like | measure_like | date_like_surface() | clock_like_surface() |
                    calendar_period_like_surface() | calendar_range_like_surface() | english_date_like_surface()) + RIGHT).optimize()


def quantity_guard_for_profile(profile):
    from ..reading_policy import ReadingProfile, resolve_profile
    if resolve_profile(profile) is ReadingProfile.LEGACY:
        return protected_quantity_graph()
    return extended_quantity_guard()
