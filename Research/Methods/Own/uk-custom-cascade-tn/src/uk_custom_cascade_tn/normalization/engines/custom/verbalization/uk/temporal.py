"""Inflected Ukrainian ordinal, calendar, and clock readings."""

import re
from collections.abc import Mapping

from ...semantics import HORIZONTAL_SPACE as SPACE
from .agreement import GENITIVE_CUE
from .numbers import cardinal
from .quantities import DURATION_UNITS, amount

_SMALL_ORDINAL = (
    "нульов",
    "перш",
    "друг",
    "трет",
    "четверт",
    "п’ят",
    "шост",
    "сьом",
    "восьм",
    "дев’ят",
    "десят",
    "одинадцят",
    "дванадцят",
    "тринадцят",
    "чотирнадцят",
    "п’ятнадцят",
    "шістнадцят",
    "сімнадцят",
    "вісімнадцят",
    "дев’ятнадцят",
)
_TENS_ORDINAL = (
    "двадцят",
    "тридцят",
    "сороков",
    "п’ятдесят",
    "шістдесят",
    "сімдесят",
    "вісімдесят",
    "дев’яност",
)
_ENDINGS = {
    "й": "ий",
    "ий": "ий",
    "ій": "ий",
    "а": "а",
    "та": "а",
    "тя": "а",
    "е": "е",
    "те": "е",
    "тє": "е",
    "го": "ого",
    "ого": "ого",
    "ього": "ого",
    "му": "ому",
    "ому": "ому",
    "ьому": "ому",
}
_THIRD = {
    "ий": "ій",
    "а": "я",
    "е": "є",
    "у": "ю",
    "ої": "ьої",
    "ій": "ій",
    "ого": "ього",
    "ому": "ьому",
    "их": "іх",
}
_MONTHS = (
    "січня",
    "лютого",
    "березня",
    "квітня",
    "травня",
    "червня",
    "липня",
    "серпня",
    "вересня",
    "жовтня",
    "листопада",
    "грудня",
)
_DATE_GENITIVE = re.compile(
    rf"\b(?:відбудеться|відбулася|з|із|від|до|після){SPACE}*$", re.IGNORECASE
)
_TIME_LOCATIVE = re.compile(rf"\b(?:о|об){SPACE}*$", re.IGNORECASE)
_TIME_ACCUSATIVE = re.compile(rf"\bна{SPACE}*$", re.IGNORECASE)


def ordinal(value: int, ending: str) -> str:
    tens, ones = divmod(value, 10)
    if value < 20:
        stem = _SMALL_ORDINAL[value]
    elif ones:
        return f"{cardinal(tens * 10, 'nominative')} {ordinal(ones, ending)}"
    else:
        stem = _TENS_ORDINAL[tens - 2]
    return stem + (_THIRD[ending] if value == 3 else ending)


def date(attrs: Mapping, prefix: str, suffix: str) -> str:
    year = attrs["year"]
    base, tail = divmod(year, 100)
    if tail == 0:  # The supported interval contains only one such year.
        spoken_year = "двохтисячного"
    else:
        spoken_year = f"{cardinal(base * 100, 'nominative')} {ordinal(tail, 'ого')}"
    day = ordinal(attrs["day"], "ого" if _DATE_GENITIVE.search(prefix) else "е")
    year_noun = "" if re.match(rf"{SPACE}+року\b", suffix, re.IGNORECASE) else " року"
    return f"{day} {_MONTHS[attrs['month'] - 1]} {spoken_year}{year_noun}"


def time(attrs: Mapping, prefix: str) -> str:
    if _TIME_LOCATIVE.search(prefix):
        ending, noun = "ій", "годині"
    elif GENITIVE_CUE.search(prefix):
        ending, noun = "ої", "години"
    elif _TIME_ACCUSATIVE.search(prefix):
        ending, noun = "у", "годину"
    else:
        ending, noun = "а", "година"
    spoken = f"{ordinal(attrs['hour'], ending)} {noun}"
    if minute := attrs["minute"]:
        spoken += " " + amount(minute, DURATION_UNITS["minute"], "nominative")
    return spoken


def written_ordinal(attrs: Mapping) -> str:
    return ordinal(attrs["value"], _ENDINGS[attrs["ending"]])
