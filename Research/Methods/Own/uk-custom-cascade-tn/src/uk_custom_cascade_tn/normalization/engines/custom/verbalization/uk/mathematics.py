"""Integer expression and fraction word forms."""

from collections.abc import Mapping

from .numbers import Case, UnavailableReading, cardinal, digits
from .temporal import ordinal

_MINUS = {"-": "мінус", "−": "мінус"}
_OPERATORS = {
    **_MINUS,
    "+": "плюс",
    "×": "помножити на",
    "*": "помножити на",
    "÷": "поділити на",
    "/": "поділити на",
    "=": "дорівнює",
}


def expression(attrs: Mapping) -> str:
    first, *rest = attrs["operands"]
    if attrs["operators"] in (("e",), ("E",)):
        marker = "і" if attrs["operators"][0] == "e" else "велика і"
        return f"{_scientific_digits(first)} {marker} {_scientific_digits(rest[0])}"
    words = [cardinal(first, "nominative")]
    for oper, value in zip(attrs["operators"], rest, strict=True):
        case = "dative" if oper == "=" else "nominative"
        words.extend((_OPERATORS[oper], cardinal(value, case)))
    return " ".join(words)


def _scientific_digits(value: str) -> str:
    symbols = {**_MINUS, "+": "плюс", ",": "кома", ".": "крапка"}
    return " ".join(
        digits(char) if char.isascii() and char.isdigit() else symbols[char] for char in value
    )


def fraction(attrs: Mapping, case: Case) -> str:
    n = attrs["numerator"]
    ending = ("у" if case == "accusative" else "а") if n == 1 else "их"
    count_case = case if n == 1 else "nominative"
    if case not in ("nominative", "accusative"):
        raise UnavailableReading("FRACTION_CASE")
    return f"{cardinal(n, count_case, 'feminine')} {ordinal(attrs['denominator'], ending)}"
