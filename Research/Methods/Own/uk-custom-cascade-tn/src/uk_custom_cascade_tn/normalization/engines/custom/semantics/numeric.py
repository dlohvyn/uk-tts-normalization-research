"""Lossless parsing for cardinals, digits, decimals, and measurements."""

import re
from itertools import product
from unicodedata import decimal

from . import HORIZONTAL_SPACE, Reading

_INTEGER = re.compile(r"(?P<lead>\d{1,3})(?P<sep>[ ,_\u00a0\u202f])\d{3}(?:(?P=sep)\d{3})*")
_DECIMAL = re.compile(r"(?P<whole>.*)(?P<sep>[,.])(?P<fraction>\d+)")
_RANGE = re.compile(
    rf"(.+?)(?:{HORIZONTAL_SPACE}*–{HORIZONTAL_SPACE}*|{HORIZONTAL_SPACE}+до{HORIZONTAL_SPACE}+)(.+)"
)
_MEASURE = re.compile(rf"(?P<number>.+?\d|\d){HORIZONTAL_SPACE}*(?P<unit>[^\d\s][^\d]*)")
_DIGIT_GROUPS = re.compile(r"\d+(?:[ \u00a0\u202f\-‑]\d+)*")

# Semantic unit IDs. Detection's lexical resources supply additional structural hints.
_UNITS = {
    alias: unit
    for unit, aliases in {
        "g": "г g грам грама граму грами грамів грамами",
        "kg": "кг kg кілограм кілограма кілограму кілограмі кілограмів кілограмами",
        "mg": "мг mg міліграм міліграма міліграмів міліграмами",
        "t": "т t тонна тонни тонну тонн тоннами",
        "mm": "мм mm міліметр міліметра міліметрів міліметрами",
        "cm": "см cm сантиметр сантиметра сантиметрів сантиметрами",
        "dm": "дм dm",
        "m": "м m метр метра метри метрів метру метрами",
        "km": "км km кілометр кілометра кілометри кілометрів кілометрами",
        "l": "л l L літр літра літри літрів літром літрами",
        "ml": "мл ml mL",
        "percent": "%",
        "degree": "°",
        "celsius": "°C °С ℃",
        "fahrenheit": "°F ℉",
        "kelvin": "K °K",
        "km/h": "км/год km/h",
        "m/s": "м/с m/s",
    }.items()
    for alias in aliases.split()
}


def _digits(text: str) -> str:
    return "".join(str(decimal(char)) for char in text)


def integer_parts(text: str) -> tuple[str, str | None] | None:
    if text.isdecimal():
        return _digits(text), None
    match = _INTEGER.fullmatch(text)
    if match is None or decimal(match["lead"][0]) == 0:
        return None
    sep = match["sep"]
    return _digits(text.replace(sep, "")), sep


def _scalar_numbers(surface: str) -> list[Reading]:
    sign = ""
    body = surface
    if surface.startswith(("+", "-", "−")):
        sign = "-" if surface[0] in "-−" else "+"
        body = surface[1:]
    readings = []
    integer = integer_parts(body)
    if integer is not None:
        digits, separator = integer
        significant = digits.lstrip("0") or "0"
        if len(significant) <= 12:
            attrs = {"value": int(sign + significant), "notation": "arabic"}
            if separator:
                attrs["grouping_separator"] = separator
            readings.append(("CARDINAL", attrs))
    match = _DECIMAL.fullmatch(body)
    if match is not None:
        whole = integer_parts(match["whole"]) if match["whole"] else ("0", None)
        if whole is not None and whole[1] != match["sep"]:
            fraction = _digits(match["fraction"])
            attrs = {
                "integer_digits": whole[0],
                "fraction_digits": fraction,
                "decimal_separator": match["sep"],
                "scale": len(fraction),
            }
            if sign:
                attrs["sign"] = sign
            readings.append(("DECIMAL", attrs))
    return readings


def number_readings(surface: str) -> list[Reading]:
    bounds = numeric_bounds(surface)
    if bounds is None:
        return _scalar_numbers(surface)
    return [
        (
            "DECIMAL" if "DECIMAL" in (left[0], right[0]) else "CARDINAL",
            {"kind": "range", "bounds": (left[1], right[1])},
        )
        for left, right in product(*map(_scalar_numbers, bounds))
    ]


def _amount(attrs: dict) -> dict:
    if "fraction_digits" not in attrs:
        return {"number_type": "CARDINAL", "value": str(attrs["value"])}
    sign = "-" if attrs.get("sign") == "-" else ""
    integer = attrs["integer_digits"].lstrip("0") or "0"
    return {
        "number_type": "DECIMAL",
        "value": f"{sign}{integer}.{attrs['fraction_digits']}",
        "scale": attrs["scale"],
    }


def measure_readings(number: str, unit: str) -> list[Reading]:
    readings = []
    for _, attrs in number_readings(number):
        if attrs.get("kind") == "range":
            bounds = tuple(_amount(bound) for bound in attrs["bounds"])
            readings.append(("MEASURE", {"kind": "range", "bounds": bounds, "unit": unit}))
        else:
            readings.append(("MEASURE", {**_amount(attrs), "unit": unit}))
    return readings


def unit_id(surface: str) -> str | None:
    # Cyrillic word aliases are case-insensitive. Preserve symbol case otherwise.
    return _UNITS.get(surface) or (
        _UNITS.get(surface.casefold()) if len(surface) > 2 and surface.isalpha() else None
    )


def numeric_bounds(surface: str) -> tuple[str, str] | None:
    match = _RANGE.fullmatch(surface)
    return (match[1], match[2]) if match is not None else None


def measurement_parts(surface: str) -> tuple[str, str] | None:
    match = _MEASURE.fullmatch(surface)
    return (match["number"], match["unit"].replace("° ", "°")) if match is not None else None


def digit_reading(surface: str) -> dict | None:
    if _DIGIT_GROUPS.fullmatch(surface) is None:
        return None
    groups = tuple(_digits(group) for group in re.findall(r"\d+", surface))
    if len(groups) == 1:
        return {"digits": groups[0]}
    return {"digits": "".join(groups), "groups": groups}


def source_readings(class_id: str, surface: str) -> list[dict]:
    if class_id == "DIGIT":
        attrs = digit_reading(surface)
        return [attrs] if attrs is not None else []
    if class_id == "MEASURE":
        parts = measurement_parts(surface)
        if parts is None or (unit := unit_id(parts[1])) is None:
            return []
        return [attrs for _, attrs in measure_readings(parts[0], unit)]
    return [attrs for label, attrs in number_readings(surface) if label == class_id]
