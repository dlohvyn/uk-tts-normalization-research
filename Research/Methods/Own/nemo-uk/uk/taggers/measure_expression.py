"""WFST measurement expressions with explicit unit and grammatical features.

Unit forms are data. Numeric relations are shared across units and cases.
Unitless dimensions and ratios are exposed only to contextual classification.
"""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import HORIZONTAL, NEMO_CHAR
from .expression_numbers import agreed_integer, decimal, integer, proper_fraction, sign, signed_number
from .quantity import SPACE, read_rows
from .scales import scale_rows, scaled_graph, scale_marker

GAP = pynutil.delete(pynini.closure(HORIZONTAL, 0, 1))
WS = pynutil.delete(HORIZONTAL)
DASH = GAP + pynini.cross("–", " до ") + GAP
TO = WS + pynini.cross("до", " до ") + WS
FROM = pynutil.delete("від") + WS + pynutil.insert("від ")
ALL = ()


@lru_cache(maxsize=1)
def rows():
    result = read_rows("measure_expression_forms.tsv")
    aliases = [a for row in result for a in row["aliases"].split("|")]
    if len(aliases) != len(set(aliases)):
        raise ValueError("Duplicate measurement expression alias")
    return result


def _rows(ids):
    return [r for r in rows() if not ids or r["id"] in ids]


def _noun(row, case, agreement):
    one = agreement == "one"
    if case == "nom":
        return row[agreement]
    if case == "acc":
        return row["acc_one"] if one else row[agreement]
    if case == "gen":
        return row["fractional"] if one else row["many"]
    return row[case + ("_one" if one else "_many")]


@lru_cache(maxsize=256)
def suffix(ids=ALL, case="nom", agreement="fractional", gender=""):
    pairs = []
    for row in _rows(ids):
        if gender and row["gender"] != gender:
            continue
        word = row["fractional"] if agreement == "fractional" else _noun(row, case, agreement)
        if word:
            pairs.extend((pynini.escape(a), pynini.escape(" " + word))
                         for a in row["aliases"].split("|"))
    return pynini.string_map(pairs).optimize() if pairs else pynini.Fst()


@lru_cache(maxsize=128)
def quantity(case="nom", ids=ALL):
    branches = []
    for gender in ("m", "f", "n"):
        for agreement in ("one", "few", "many"):
            ending = suffix(ids, case, agreement, gender)
            if ending.start() != -1:
                branches.append(agreed_integer(case, gender, agreement) + GAP + ending)
    fraction = suffix(ids, case, "fractional")
    if fraction.start() != -1:
        branches.append(decimal(case) + GAP + fraction)
        # Formal proper fractions retain their written numerator and denominator.
        branches.append(proper_fraction(case) + GAP + fraction)
    return (pynini.closure(sign(), 0, 1) + pynini.union(*branches)).optimize()


@lru_cache(maxsize=1)
def dimension_values():
    sep = GAP + pynini.union(*(pynini.cross(s, " на ") for s in ("×", "x", "х"))) + GAP
    return (signed_number("nom") + sep +
            pynini.closure(signed_number("nom") + sep, 0, 2)).optimize()


@lru_cache(maxsize=1)
def unitless_dimension():
    return (dimension_values() + signed_number("nom")).optimize()


@lru_cache(maxsize=1)
def unitless_ratio():
    return (signed_number("nom") + pynini.cross(":", " до ") +
            signed_number("gen")).optimize()


# Mixed bounds are limited to compatible physical dimensions.
_GROUPS = (
    ("km", "m", "dm", "cm", "mm", "inch", "foot", "yard", "mile"),
    ("kg", "g", "mg", "tonne", "oz", "lb"),
    ("l", "ml", "gal"),
    ("celsius",), ("fahrenheit",), ("percent",),
)


@lru_cache(maxsize=1)
def scaled_genitive():
    """Number and scale noun in the genitive, retaining the written scale."""
    branches = []
    for row in scale_rows():
        for agreement in ("one", "few", "many"):
            noun = row["fractional"] if agreement == "one" else row["many"]
            branches.append(agreed_integer("gen", row["gender"], agreement) +
                            SPACE + pynutil.insert(noun) + scale_marker(row))
        branches.append(decimal("gen") + SPACE + pynutil.insert(row["fractional"]) +
                        scale_marker(row))
    return (pynini.closure(sign(), 0, 1) + pynini.union(*branches)).optimize()


@lru_cache(maxsize=1)
def scaled_ranges():
    units = suffix(ALL, "gen", "many")
    branches = []
    for row in scale_rows():
        marker = pynini.union(*(pynini.accep(pynini.escape(a)) for a in row["aliases"].split("|")))
        any_char = pynini.closure(NEMO_CHAR)
        domain = any_char + marker
        upper = pynini.compose(domain, scaled_genitive())
        lower = signed_number("gen", row["gender"])
        branches.extend((pynutil.insert("від ") + lower + DASH + upper + GAP + units,
                         FROM + lower + TO + upper + GAP + units))
    return pynini.union(*branches).optimize()


@lru_cache(maxsize=1)
def measure_graph():
    single = quantity("nom")
    tolerance = (signed_number("nom") + GAP + pynini.cross("±", " плюс-мінус ") +
                 GAP + quantity("nom"))
    comparisons = (pynini.union(*(pynini.cross(a, b) for a,b in (
        ("≤", "не більше ніж "), ("≥", "не менше ніж "), ("<", "менше ніж "),
        (">", "більше ніж "), ("≈", "приблизно ")))) + GAP + single)
    dimension = dimension_values() + quantity("nom")
    rate = quantity("nom") + GAP + pynini.cross("/", " на ") + GAP + quantity("acc")
    compact = (pynutil.insert("від ") + signed_number("gen") + DASH + quantity("gen") |
               FROM + signed_number("gen") + TO + quantity("gen"))
    ranges = [compact]
    for ids in _GROUPS:
        left, right = quantity("gen", ids), quantity("gen", ids)
        ranges.extend((pynutil.insert("від ") + left + DASH + right,
                       FROM + left + TO + right))
    compound = []
    for major, minor in (("m","cm"),("km","m"),("kg","g"),("l","ml"),("foot","inch")):
        compound.append(quantity("nom", (major,)) + WS + SPACE +
                        quantity("nom", (minor,)))
    scaled = []
    # A scale noun is followed by a genitive plural unit.
    scale_units = suffix(ALL, "gen", "many")
    for kind in ("cardinal", "decimal", "fraction"):
        scaled.append(scaled_graph(kind) + GAP + scale_units)
    return pynini.union(single, tolerance, comparisons, dimension, rate,
                        *ranges, *compound, *scaled, scaled_ranges()).optimize()


@lru_cache(maxsize=6)
def measure_case_graph(case):
    """Context-selected single quantities. Complex expressions use their own case."""
    if case == "gen":
        return (quantity(case) | scaled_genitive() + GAP + suffix(ALL, "gen", "many")).optimize()
    return quantity(case)
