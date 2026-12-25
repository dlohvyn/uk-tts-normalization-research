"""Calendar, clock and written ordinal candidate rules."""

import re
from datetime import date

from . import HORIZONTAL_SPACE as SPACE
from . import Reading

_DAY_FIRST = re.compile(r"([0-9]{1,2})[.]([0-9]{2})[.]([0-9]{4})")
_ISO_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_HYPHEN_DATE = re.compile(r"[0-9]{1,2}-[0-9]{2}-[0-9]{4}")
_TIME = re.compile(r"([0-9]{1,2}):([0-9]{2})")
_CLOCK_CUE = re.compile(
    rf"\b(?:о|об|час|(?:початок|зустріч|старт)(?:{SPACE}+на)?)"
    rf"{SPACE}*[:—–-]?{SPACE}*$",
    re.IGNORECASE,
)
_ORDINAL_ENDINGS = (
    "й",
    "ий",
    "ій",
    "а",
    "та",
    "тя",
    "е",
    "те",
    "тє",
    "го",
    "ого",
    "ього",
    "му",
    "ому",
    "ьому",
)
_ORDINAL = re.compile(rf"([0-9]{{1,3}})[-‑]({'|'.join(_ORDINAL_ENDINGS)})", re.IGNORECASE)


def _date(surface: str) -> dict | None:
    if match := _DAY_FIRST.fullmatch(surface):
        day, month, year = map(int, match.groups())
    elif match := _ISO_DATE.fullmatch(surface):
        year, month, day = map(int, match.groups())
    else:
        return None
    try:
        date(year, month, day)
    except ValueError:
        return None
    if 1901 <= year <= 2099:
        return {"year": year, "month": month, "day": day}
    return None


def date_notation(surface: str) -> bool:
    return any(pattern.fullmatch(surface) for pattern in (_DAY_FIRST, _ISO_DATE, _HYPHEN_DATE))


def read(surface: str, prefix: str) -> Reading | None:
    if attrs := _date(surface):
        return "DATE", attrs
    if (match := _TIME.fullmatch(surface)) and _CLOCK_CUE.search(prefix):
        hour, minute = map(int, match.groups())
        if hour < 24 and minute < 60:
            return "TIME", {"hour": hour, "minute": minute}
    if match := _ORDINAL.fullmatch(surface):
        value, ending = match.groups()
        if 0 < int(value) < 100:
            return "ORDINAL", {"value": int(value), "ending": ending.lower()}
    return None
