"""Local agreement and word forms for numeric values and measurements."""

from collections.abc import Mapping

from ...semantics.numeric import measurement_parts, numeric_bounds
from .agreement import Grammar
from .numbers import Gender, cardinal, decimal_words, unit_forms


def _sign(words: str, surface: str) -> str:
    if surface.startswith(("-", "−")):
        return "мінус " + words
    if surface.startswith("+"):
        return "плюс " + words
    return words


def _scalar(attrs: Mapping, surface: str, grammar: Grammar) -> str:
    if "fraction_digits" in attrs:
        words = decimal_words(attrs["integer_digits"], attrs["fraction_digits"], grammar.case)
    else:
        words = cardinal(abs(attrs["value"]), grammar.case, grammar.gender)
    return _sign(words, surface)


def measure(attrs: Mapping, surface: str, grammar: Grammar) -> str:
    unit = unit_forms(attrs["unit"])
    number = measurement_parts(surface)[0]
    if "bounds" in attrs:
        sources = numeric_bounds(number)
        amounts = attrs["bounds"]
        prefix = "" if grammar.external_from else "від "
        left = _amount(amounts[0], sources[0], grammar, unit.gender)
        right = _amount(amounts[1], sources[1], grammar, unit.gender)
        words = f"{prefix}{left} до {right}"
        amount = amounts[1]
    else:
        amount = attrs
        words = _amount(amount, number, grammar, unit.gender)
    if amount["number_type"] == "DECIMAL":
        noun = unit.genitive + unit.suffix
    else:
        noun = unit.noun(int(amount["value"]), grammar.case)
    return f"{words} {noun}"


def _amount(attrs: Mapping, surface: str, grammar: Grammar, gender: Gender) -> str:
    if attrs["number_type"] == "DECIMAL":
        whole, _, fraction = attrs["value"].removeprefix("-").partition(".")
        words = decimal_words(whole, fraction, grammar.case)
    else:
        words = cardinal(abs(int(attrs["value"])), grammar.case, gender)
    return _sign(words, surface)


def number(attrs: Mapping, surface: str, grammar: Grammar) -> str:
    if "bounds" not in attrs:
        return _scalar(attrs, surface, grammar)
    sources = numeric_bounds(surface)
    left = _scalar(attrs["bounds"][0], sources[0], grammar)
    right = _scalar(attrs["bounds"][1], sources[1], grammar)
    prefix = "" if grammar.external_from else "від "
    return f"{prefix}{left} до {right}"
