"""Arithmetic and fraction candidate rules."""

import re

from ....span_detection.catalog_rules.common.math import SCIENTIFIC
from . import HORIZONTAL_SPACE as SPACE
from . import Reading

_FRACTION = re.compile(r"([0-9]{1,6})/([0-9]{1,2})")
_MATH_CUE = re.compile(rf"\b(?:вираз|обчисліть|порахуйте){SPACE}*[:—–-]?{SPACE}*$", re.IGNORECASE)
_CODE_CUE = re.compile(rf"\b(?:код|артикул|серія|модель){SPACE}*[:—–-]?{SPACE}*$", re.IGNORECASE)
_MATH = re.compile(rf"[0-9]{{1,9}}(?:{SPACE}*[-−+×*÷=/]{SPACE}*[0-9]{{1,9}}){{1,3}}")
_DATE_CUE = re.compile(
    rf"\b(?:дата|календар|заплановано на){SPACE}*[:—–-]?{SPACE}*$", re.IGNORECASE
)


def _math(surface: str, prefix: str) -> dict | None:
    if not _MATH.fullmatch(surface):
        return None
    operators = tuple(re.findall(r"[-−+×*÷=/]", surface))
    if set(operators) <= {"-", "/"} and not (
        re.search(r"\s[-/]|[-/]\s", surface) or _MATH_CUE.search(prefix)
    ):
        return None
    if "=" in operators[:-1]:
        return None
    operands = tuple(map(int, re.findall(r"[0-9]+", surface)))
    return {"operands": operands, "operators": operators}


def read(surface: str, prefix: str) -> Reading | None:
    if scientific := SCIENTIFIC.fullmatch(surface):
        if _CODE_CUE.search(prefix):
            return None
        mantissa, marker, exponent = scientific.groups()
        return "MATH", {"operands": (mantissa, exponent), "operators": (marker,)}
    if attrs := _math(surface, prefix):
        return "MATH", attrs
    if (match := _FRACTION.fullmatch(surface)) and not _DATE_CUE.search(prefix):
        numerator, denominator = map(int, match.groups())
        if 2 <= denominator < 100:
            return "FRACTION", {"numerator": numerator, "denominator": denominator}
    return None
