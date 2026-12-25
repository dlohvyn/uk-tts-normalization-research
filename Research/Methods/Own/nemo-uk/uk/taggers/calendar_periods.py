"""Calendar period relations; Roman notation is not a separate class."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, HORIZONTAL
from .ordinal import ordinal_graph
from .date import year_domains
from .quantity import alias_acceptor
from .ranges import RANGE_SEPARATOR

SPACE = pynutil.insert(" ")
GAP = pynutil.delete(HORIZONTAL)
ACADEMIC_MARKERS = ("навчальний рік", "н. р.")
CENTURY_MARKERS = ("століття", "столітті", "ст.")
MILLENNIUM_MARKERS = ("тисячоліття", "тисячолітті")
DECADE_SUFFIXES = ("-ті", "‐ті", "‑ті")


def _roman(n):
    # Canonical uppercase subtractive notation, generated at compile time.
    result = []
    for value, symbol in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
                          (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
                          (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        count, n = divmod(n, value)
        result.append(symbol * count)
    return "".join(result)


@lru_cache(maxsize=3)
def roman_number_graph(maximum=99):
    if type(maximum) is not int or not 1 <= maximum <= 3999:
        raise ValueError("Roman domain must be in 1..3999")
    return pynini.string_map([(_roman(n), str(n)) for n in range(1, maximum + 1)]).optimize()


def _period_number(maximum, form):
    decimal = pynini.union(*(str(n) for n in range(1, maximum + 1)))
    return pynini.compose(decimal | roman_number_graph(maximum), ordinal_graph(form)).optimize()


@lru_cache(maxsize=1)
def _periods():
    branches = []
    # Deliberately bounded calendar magnitude policy for this checkpoint.
    # Full markers select the neuter case explicitly; abbreviation defaults
    # to nominative and requires later contextual inflection.
    for maximum, markers in ((99, CENTURY_MARKERS), (9, MILLENNIUM_MARKERS)):
        for marker in markers:
            locative = marker.endswith("ті")
            bound = _period_number(maximum, "n_loc" if locative else "n_nom")
            spoken = "століття" if marker == "ст." else marker
            suffix = GAP + pynutil.delete(marker) + SPACE + pynutil.insert(spoken)
            branches.extend((bound + suffix, bound + RANGE_SEPARATOR + bound + suffix))
    return pynini.union(*branches).optimize()


@lru_cache(maxsize=1)
def _decades():
    # No century inference for the short decade; retain the written magnitude.
    domain = pynini.union(*(str(n) for n in range(10, 100, 10)),
                         *(str(n) for n in range(1000, 10000, 10))).optimize()
    number = pynini.compose(domain, ordinal_graph("pl_nom"))
    suffix = pynutil.delete(alias_acceptor(DECADE_SUFFIXES)) + GAP + "роки"
    return (number + SPACE + suffix).optimize()


@lru_cache(maxsize=1)
def academic_year_surface():
    """Validated adjacent-year pairs, with explicit short second-year expansion.

    Generate the finite YEAR-pair domain, not a table of verbalizations.
    Full second year or exactly its two-digit suffix is accepted.
    """
    pairs = []
    for year in range(1000, 9999):
        following = year + 1
        canonical = f"{year}/{following}"
        pairs.extend(((canonical, canonical), (f"{year}/{following % 100:02d}", canonical)))
    return pynini.string_map(pairs).optimize()


@lru_cache(maxsize=1)
def _academic():
    year, _ = year_domains()
    ordinal = pynini.compose(year, ordinal_graph("m_nom"))
    verbalization = ordinal + pynini.cross("/", " — ") + ordinal
    pair = pynini.compose(academic_year_surface(), verbalization).optimize()
    return (pair + GAP + pynutil.delete(alias_acceptor(ACADEMIC_MARKERS)) +
            pynutil.insert(" навчальний рік")).optimize()


@lru_cache(maxsize=1)
def calendar_period_graph():
    """Initial period/academic-year DATE graph; no bare slash inference."""
    year, _ = year_domains()
    ordinal = pynini.compose(year, ordinal_graph("m_nom"))
    year_range = (ordinal + RANGE_SEPARATOR + ordinal + GAP +
                  pynutil.delete("рр.") + pynutil.insert(" роки"))
    return (_periods() | _decades() | _academic() | year_range).optimize()


@lru_cache(maxsize=1)
def calendar_period_like_surface():
    """Guard recognized malformed periods and academic years."""
    digits = pynini.closure(DIGIT, 1)
    roman = pynini.closure(alias_acceptor(tuple("IVXLCDM")), 1)
    number = digits | roman
    mark = HORIZONTAL + alias_acceptor(CENTURY_MARKERS + MILLENNIUM_MARKERS)
    dash = pynini.closure(HORIZONTAL, 0, 1) + "–" + pynini.closure(HORIZONTAL, 0, 1)
    academic = digits + "/" + digits + HORIZONTAL + alias_acceptor(ACADEMIC_MARKERS)
    decade = digits + alias_acceptor(DECADE_SUFFIXES) + HORIZONTAL + "роки"
    year_range = digits + dash + digits + HORIZONTAL + "рр."
    return (number + mark | number + dash + number + mark |
            academic | decade | year_range).optimize()
