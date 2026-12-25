"""Compact DATE ranges; preserve written bounds and shared components."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, HORIZONTAL
from .ordinal import ordinal_graph
from .quantity import alias_acceptor
from .temporal import two_digit_number

GAP = pynutil.delete(HORIZONTAL)
FROM = pynutil.insert("від ")
TO = pynini.cross("–", " до ")


def _day(low, high, padded=False):
    return two_digit_number(low, high, ordinal_graph("n_gen"), allow_single=not padded)


@lru_cache(maxsize=1)
def calendar_range_graph():
    # Lazy import avoids a module cycle with date_extended._automatic.
    from .date_extended import calendar_rows, _years, OPTIONAL_MARKER, _month_number
    year, leap, _ = _years()
    shared_partial, shared_full, repeated_partial, repeated_full = [], [], [], []
    for row in calendar_rows():
        days = int(row["days"])
        feb = row["month"] == "02"
        maxday = 29 if feb else days
        month = row["genitive"]
        text_marker = GAP + pynutil.delete(alias_acceptor((month, row["abbreviation"])))
        spoken_month = pynutil.insert(" " + month)
        ordinary = _day(1, days)
        partial = _day(1, maxday)
        shared_partial.append(FROM + partial + TO + partial + text_marker + spoken_month)
        def shared(lower, upper, years):
            return (FROM + lower + TO + upper + text_marker + spoken_month +
                    GAP + pynutil.insert(" ") + years + pynutil.insert(" року") +
                    OPTIONAL_MARKER)
        shared_full.append(shared(ordinary, ordinary, year))
        if feb:
            # A shared year must be leap when either written endpoint is 29.
            last = _day(29, 29)
            shared_full.extend((shared(last, partial, leap), shared(ordinary, last, leap)))
        dot_month = pynutil.delete(".") + pynutil.delete(_month_number(row, padded=True))
        # Repeated day/month bounds: each explicitly written month retained.
        repeated_partial.extend((partial + text_marker + spoken_month,
                                 _day(1, maxday, padded=True) + dot_month + spoken_month))
        def full_bound(day, marker, sep, years):
            return (day + marker + spoken_month + sep + pynutil.insert(" ") +
                    years + pynutil.insert(" року") + OPTIONAL_MARKER)
        repeated_full.extend((full_bound(ordinary, text_marker, GAP, year),
                              full_bound(ordinary, dot_month, pynutil.delete("."), year)))
        if feb:
            last = _day(29, 29)
            repeated_full.extend((full_bound(last, text_marker, GAP, leap),
                                  full_bound(last, dot_month, pynutil.delete("."), leap)))
    partial_bounds = pynini.union(*repeated_partial).optimize()
    full_bounds = pynini.union(*repeated_full).optimize()
    return pynini.union(*shared_partial, *shared_full,
                        FROM + partial_bounds + TO + partial_bounds,
                        FROM + full_bounds + TO + full_bounds).optimize()


@lru_cache(maxsize=1)
def calendar_range_like_surface():
    from .date_extended import calendar_rows, YEAR_MARKER
    digits = pynini.closure(DIGIT, 1, 2)
    year = pynini.closure(DIGIT, 2, 4)
    names = alias_acceptor([a for r in calendar_rows() for a in (r["genitive"], r["abbreviation"])])
    year_marker = pynini.closure(HORIZONTAL + YEAR_MARKER, 0, 1)
    text_bound = digits + HORIZONTAL + names
    dot_bound = digits + "." + digits
    full_text = text_bound + HORIZONTAL + year + year_marker
    full_dot = dot_bound + "." + year + year_marker
    dash = pynini.closure(HORIZONTAL, 0, 1) + "–" + pynini.closure(HORIZONTAL, 0, 1)
    bound = text_bound | dot_bound | full_text | full_dot
    shared = digits + dash + text_bound + pynini.closure(HORIZONTAL + year + year_marker, 0, 1)
    return (shared | bound + dash + bound).optimize()
