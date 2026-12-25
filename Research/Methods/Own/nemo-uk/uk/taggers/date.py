"""Gregorian dates, 1000..9999, with exact calendar validity."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT
from .cardinal import NONZERO
from .ordinal import ordinal_graph
from .quantity import read_rows
from .temporal import two_digit_domain, two_digit_number


def year_domains():
    year = (NONZERO + pynini.closure(DIGIT, 3, 3)).optimize()
    multiples4 = pynini.union(*(f"{i:02d}" for i in range(4, 100, 4)))
    # Divisible by 4 except centuries not divisible by 400.
    leap = pynini.intersect(
        year, pynini.closure(DIGIT, 2, 2) + multiples4 |
        multiples4 + "00"
    ).optimize()
    return year, leap


@lru_cache(maxsize=1)
def _build():
    rows = read_rows("months.tsv")
    if {row["month"] for row in rows} != {f"{n:02d}" for n in range(1, 13)}:
        raise ValueError("Incomplete month lexicon")
    year, leap = year_domains()
    year_gen = pynini.compose(year, ordinal_graph("m_gen"))
    leap_gen = pynini.compose(leap, ordinal_graph("m_gen"))
    year_nom = pynini.compose(year, ordinal_graph("m_nom"))
    leap_nom = pynini.compose(leap, ordinal_graph("m_nom"))
    day = ordinal_graph("n_nom")
    dmy, iso = [], []
    leap_row = next(row for row in rows if row["month"] == "02")
    for row in rows:
        month, days, spoken = row["month"], int(row["days"]), row["genitive"]
        number = two_digit_number(1, days, day, allow_single=True)
        # Local form: DD.MM.YYYY or D.MM.YYYY. Month is always two digits.
        dmy.append(number + pynini.cross("." + month + ".", " " + spoken + " "))
        # ISO form keeps year first, then day and month in natural order.
        iso_day = two_digit_number(1, days, day)
        iso.append(pynutil.delete("-" + month + "-") + iso_day +
                   pynutil.insert(" " + spoken))
    february = leap_row["genitive"]
    dmy_normal = pynini.union(*dmy) + year_gen + pynutil.insert(" року")
    dmy_leap = (pynini.cross("29.02.", "двадцять дев’яте " + february + " ") +
                leap_gen + pynutil.insert(" року"))
    iso_normal = year_nom + pynutil.insert(" рік, ") + pynini.union(*iso)
    iso_leap = (leap_nom + pynini.cross("-02-29", " рік, двадцять дев’яте " + february))
    return pynini.union(dmy_normal, dmy_leap, iso_normal, iso_leap).optimize()


def date_graph():
    return _build().copy()
