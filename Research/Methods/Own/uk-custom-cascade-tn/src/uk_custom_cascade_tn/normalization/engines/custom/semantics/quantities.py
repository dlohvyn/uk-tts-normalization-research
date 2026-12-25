"""Ukrainian duration and currency candidate rules."""

import re

from . import HORIZONTAL_SPACE as SPACE
from . import Reading

_DURATION_UNIT = {
    "год": "hour",
    "година": "hour",
    "години": "hour",
    "годин": "hour",
    "хв": "minute",
    "хвилина": "minute",
    "хвилини": "minute",
    "хвилин": "minute",
    "с": "second",
    "сек": "second",
    "секунда": "second",
    "секунди": "second",
    "секунд": "second",
    "день": "day",
    "дні": "day",
    "днів": "day",
}
_DURATION_PART = rf"([0-9]{{1,6}}){SPACE}+({'|'.join(_DURATION_UNIT)})"
_DURATION = re.compile(rf"{_DURATION_PART}(?:\.?{SPACE}+{_DURATION_PART}){{0,3}}", re.IGNORECASE)
_PART = re.compile(_DURATION_PART, re.IGNORECASE)
_DURATION_ORDER = ("day", "hour", "minute", "second")
_AMOUNT = r"([0-9]{1,9})(?:[,.]([0-9]{1,2}))?"
_UAH_PREFIX = re.compile(rf"₴{SPACE}*{_AMOUNT}")
_UAH_SUFFIX = re.compile(
    rf"{_AMOUNT}{SPACE}*(?:грн|UAH|₴|гривня|гривні|гривень|гривню)", re.IGNORECASE
)


def _durations(surface: str) -> tuple:
    if not _DURATION.fullmatch(surface):
        return ()
    parts = tuple((int(n), _DURATION_UNIT[unit.lower()]) for n, unit in _PART.findall(surface))
    order = [_DURATION_ORDER.index(unit) for _, unit in parts]
    return parts if order == sorted(set(order)) else ()


def read(surface: str) -> Reading | None:
    if match := _UAH_PREFIX.fullmatch(surface) or _UAH_SUFFIX.fullmatch(surface):
        major, minor = match.groups()
        return "MONEY", {
            "currency": "UAH",
            "major": int(major),
            "minor": int((minor or "").ljust(2, "0")),
        }
    if parts := _durations(surface):
        return "DURATION", {"parts": parts}
    return None
