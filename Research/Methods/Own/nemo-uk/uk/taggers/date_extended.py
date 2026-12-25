"""Calendar DATE formats with explicit locale for ambiguous input notation.

No inferred century, year, calendar or context. Raw ISO recognition remains
in the graph; public DATE reading routes its components before verbalization.
"""
from functools import lru_cache

import pynini
from pynini.lib import pynutil, rewrite

from ..graph_utils import DIGIT, HORIZONTAL
from .date import year_domains, date_graph
from .ordinal import ordinal_graph
from .quantity import read_rows, alias_acceptor
from .temporal import two_digit_number
from .calendar_periods import calendar_period_graph
from .calendar_ranges import calendar_range_graph

LOCALES = ("uk-UA", "en-GB", "en-US")
SPACE = pynutil.insert(" ")
GAP = pynutil.delete(HORIZONTAL)
YEAR_MARKER = alias_acceptor(("р.", "року"))
OPTIONAL_MARKER = pynini.closure(GAP + pynutil.delete(YEAR_MARKER), 0, 1)


@lru_cache(maxsize=1)
def calendar_rows():
    base = {r["month"]: r for r in read_rows("months.tsv")}
    forms = read_rows("months_extended.tsv")
    if len(forms) != 12 or set(base) != {r["month"] for r in forms}:
        raise ValueError("Incomplete month registry")
    return tuple({**base[r["month"]], **r} for r in forms)


@lru_cache(maxsize=1)
def _years():
    year, leap = year_domains()
    gen = ordinal_graph("m_gen")
    # Short years 01..99 are read literally, never expanded into a century.
    short = two_digit_number(1, 99, gen)
    short_leap = pynini.compose(pynini.union(*(f"{n:02d}" for n in range(4, 100, 4))), short)
    return ((pynini.compose(year, gen) | short).optimize(),
            (pynini.compose(leap, gen) | short_leap).optimize(),
            pynini.compose(year, gen).optimize())


def _day(low, high, padded=False):
    return two_digit_number(low, high, ordinal_graph("n_nom"), allow_single=not padded)


def _month_number(row, padded=False):
    n = int(row["month"])
    return alias_acceptor((row["month"],) if padded else tuple(dict.fromkeys((row["month"], str(n)))))


def _word_day(low, high, english=False):
    base = _day(low, high)
    if not english:
        return base
    # Validate English ordinal endings, including the teen exceptions.
    def ending(n):
        return "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    surface = pynini.string_map([(str(n) + ending(n), str(n)) for n in range(low, high + 1)])
    return (base | pynini.compose(surface, base)).optimize()


def _numeric(order, separator, *, partial):
    year, leap, full_year = _years()
    sep = pynutil.delete(separator)
    full, parts = [], []
    for row in calendar_rows():
        normal = int(row["days"])
        spoken = row["genitive"]
        marker = pynutil.delete(_month_number(row))
        for low, high, years in [(1, normal, year)] + ([(29, 29, leap)] if row["month"] == "02" else []):
            day = _day(low, high)
            # MDY's month identity is encoded by the branch, so a finite
            # month lexicon permits local output reordering without a year buffer.
            pair = (day + sep + marker if order == "DMY" else marker + sep + day)
            full.append(pair + pynutil.insert(" " + spoken + " ") + sep +
                        years + pynutil.insert(" року") + OPTIONAL_MARKER)
        if partial:
            maxday = 29 if row["month"] == "02" else normal
            # For automatic dot DM, require both fields padded. Other dot
            # forms may denote non-date numeric notation.
            padded = separator == "."
            day = _day(1, maxday, padded=padded)
            mark = pynutil.delete(_month_number(row, padded=padded))
            pair = day + sep + mark if order == "DMY" else mark + sep + day
            parts.append(pair + pynutil.insert(" " + spoken))
            parts.append(pynutil.delete(_month_number(row, padded=padded)) + sep +
                         pynutil.insert(row["nominative"] + " ") + full_year +
                         pynutil.insert(" року") + OPTIONAL_MARKER)
    return pynini.union(*(full + parts)).optimize()


def _textual(locale):
    year, leap, full_year = _years()
    english = locale != "uk-UA"
    full, parts = [], []
    for row in calendar_rows():
        spoken = row["genitive"]
        normal = int(row["days"])
        names = row["english"].split("|") if english else [spoken, row["abbreviation"]]
        month = pynutil.delete(alias_acceptor(names))
        month_first = locale == "en-US"
        def pair(low, high):
            day = _word_day(low, high, english)
            surface = month + GAP + day if month_first else day + GAP + month
            return surface + pynutil.insert(" " + spoken)
        year_sep = (pynini.closure(pynutil.delete(","), 0, 1) + GAP
                    if month_first else GAP)
        for low, high, years in [(1, normal, year)] + ([(29, 29, leap)] if row["month"] == "02" else []):
            full.append(pair(low, high) + year_sep + SPACE + years +
                        pynutil.insert(" року") + OPTIONAL_MARKER)
        parts.append(pair(1, 29 if row["month"] == "02" else normal))
        standalone = row["english"].split("|") if english else [row["nominative"], row["abbreviation"]]
        parts.append(pynutil.delete(alias_acceptor(standalone)) + GAP +
                     pynutil.insert(row["nominative"] + " ") + full_year +
                     pynutil.insert(" року") + OPTIONAL_MARKER)
    return pynini.union(*(full + parts)).optimize()


@lru_cache(maxsize=1)
def _year_marked():
    year, _ = year_domains()
    # рік/року overlap elapsed-year DURATION. Do not force a class on
    # those bare spans in the automatic classifier. Use explicit DATE API.
    return (pynini.compose(year, ordinal_graph("m_nom")) + GAP +
            pynini.cross("р.", " рік") |
            pynini.compose(year, ordinal_graph("m_loc")) + GAP +
            pynini.cross("році", " році")).optimize()


@lru_cache(maxsize=1)
def _automatic():
    # Existing ISO order remains a known compatibility gap.
    return (date_graph() | _numeric("DMY", ".", partial=True) |
            _textual("uk-UA") | _year_marked() | calendar_period_graph() |
            calendar_range_graph()).optimize()


def date_extended_graph():
    """Automatic nonlegacy DATE; ambiguous slash forms not added here."""
    return _automatic().copy()


@lru_cache(maxsize=3)
def _explicit(locale):
    year, _ = year_domains()
    # The written year marker is preserved; a space is inserted after
    # consuming its written separator.
    marked = (pynini.compose(year, ordinal_graph("m_nom")) + GAP + SPACE + "рік" |
              pynini.compose(year, ordinal_graph("m_gen")) + GAP + SPACE + "року")
    if locale == "uk-UA":
        return (_automatic() | marked | _numeric("DMY", "/", partial=True)).optimize()
    order = "MDY" if locale == "en-US" else "DMY"
    return (_numeric(order, "/", partial=True) | _textual(locale) |
            date_graph()).optimize()


def date_format_graph(format_locale="uk-UA"):
    """Explicit DATE request with independent input format locale."""
    if format_locale not in LOCALES:
        raise ValueError("Unsupported date format locale")
    return _explicit(format_locale).copy()


def read_date(raw, *, format_locale="uk-UA", cache_dir=None):
    from ..date_routing import read_routed_date
    return read_routed_date(raw, format_locale=format_locale, cache_dir=cache_dir)


@lru_cache(maxsize=3)
def localized_date_relation(locale):
    """Additional sentence domains only when a format locale is supplied.

    Full slash dates and English textual forms; two-field slash ambiguity
    remains available only via explicitly classified DATE spans.
    """
    if locale not in LOCALES:
        raise ValueError("Unsupported date format locale")
    order = "MDY" if locale == "en-US" else "DMY"
    relation = _numeric(order, "/", partial=False)
    if locale != "uk-UA":
        relation |= _textual(locale)
    return relation.optimize()


@lru_cache(maxsize=1)
def english_date_like_surface():
    digits = pynini.closure(DIGIT, 1, 2)
    day = digits + pynini.closure(alias_acceptor(("st", "nd", "rd", "th")), 0, 1)
    year = pynini.closure(DIGIT, 2, 4)
    month = alias_acceptor([a for r in calendar_rows() for a in r["english"].split("|")])
    year_tail = HORIZONTAL + year
    return (day + HORIZONTAL + month + pynini.closure(year_tail, 0, 1) |
            month + HORIZONTAL + day +
            pynini.closure(pynini.closure(",", 0, 1) + year_tail, 0, 1) |
            month + HORIZONTAL + year).optimize()


@lru_cache(maxsize=1)
def date_like_surface():
    """Protect recognizable invalid textual or separated numeric dates."""
    digits = pynini.closure(DIGIT, 1, 2)
    year = pynini.closure(DIGIT, 2, 4)
    names = [a for r in calendar_rows() for a in (r["genitive"], r["abbreviation"])]
    standalone = [a for r in calendar_rows() for a in (r["nominative"], r["abbreviation"])]
    text = digits + HORIZONTAL + alias_acceptor(names)
    marker = HORIZONTAL + YEAR_MARKER
    suffix = pynini.closure(marker, 0, 1)
    full_dot = digits + "." + digits + "." + year
    full_slash = digits + "/" + digits + "/" + year
    return (text + pynini.closure(HORIZONTAL + year + suffix, 0, 1) |
            alias_acceptor(standalone) + HORIZONTAL + year + suffix |
            full_dot + suffix | full_slash + suffix).optimize()
