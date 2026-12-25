"""Ukrainian numeral and unit forms used by the natural_tts rules."""

from dataclasses import dataclass
from typing import Literal

type Case = Literal["nominative", "genitive", "dative", "accusative"]
type Gender = Literal["masculine", "feminine", "neuter"]

_NOMINATIVE = [
    "нуль",
    "один",
    "два",
    "три",
    "чотири",
    "п’ять",
    "шість",
    "сім",
    "вісім",
    "дев’ять",
    "десять",
    "одинадцять",
    "дванадцять",
    "тринадцять",
    "чотирнадцять",
    "п’ятнадцять",
    "шістнадцять",
    "сімнадцять",
    "вісімнадцять",
    "дев’ятнадцять",
]
_GENITIVE = [
    "нуля",
    "одного",
    "двох",
    "трьох",
    "чотирьох",
    "п’яти",
    "шести",
    "семи",
    "восьми",
    "дев’яти",
    "десяти",
    "одинадцяти",
    "дванадцяти",
    "тринадцяти",
    "чотирнадцяти",
    "п’ятнадцяти",
    "шістнадцяти",
    "сімнадцяти",
    "вісімнадцяти",
    "дев’ятнадцяти",
]
_DATIVE = ["нулю", "одному", "двом", "трьом", "чотирьом", *_GENITIVE[5:]]

_TENS = (
    "",
    "",
    "двадцять",
    "тридцять",
    "сорок",
    "п’ятдесят",
    "шістдесят",
    "сімдесят",
    "вісімдесят",
    "дев’яносто",
)
_OBLIQUE_TENS = (
    "",
    "",
    "двадцяти",
    "тридцяти",
    "сорока",
    "п’ятдесяти",
    "шістдесяти",
    "сімдесяти",
    "вісімдесяти",
    "дев’яноста",
)
_HUNDREDS = {
    "nominative": (
        "",
        "сто",
        "двісті",
        "триста",
        "чотириста",
        "п’ятсот",
        "шістсот",
        "сімсот",
        "вісімсот",
        "дев’ятсот",
    ),
    "genitive": (
        "",
        "ста",
        "двохсот",
        "трьохсот",
        "чотирьохсот",
        "п’ятисот",
        "шестисот",
        "семисот",
        "восьмисот",
        "дев’ятисот",
    ),
    "dative": (
        "",
        "ста",
        "двомстам",
        "трьомстам",
        "чотирьомстам",
        "п’ятистам",
        "шестистам",
        "семистам",
        "восьмистам",
        "дев’ятистам",
    ),
}
_FRACTION_STEMS = (
    "",
    "десят",
    "сот",
    "тисячн",
    "десятитисячн",
    "стотисячн",
    "мільйонн",
    "десятимільйонн",
    "стомільйонн",
    "мільярдн",
    "десятимільярдн",
    "стомільярдн",
    "трильйонн",
)
_FEMININE_ENDINGS = {
    "nominative": ("а", "их"),
    "accusative": ("у", "их"),
    "genitive": ("ої", "их"),
    "dative": ("ій", "им"),
}
_LIMIT = 10**12


class UnavailableReading(ValueError):
    """The requested value or form is outside the reading policy."""


def _count_form(value: int) -> int:
    end = abs(value) % 100
    if 11 <= end <= 14:
        return 2
    digit = end % 10
    return 0 if digit == 1 else 1 if 2 <= digit <= 4 else 2


def _chunk(value: int, case: Case, gender: Gender) -> list[str]:
    direct = case in ("nominative", "accusative")
    small = _NOMINATIVE if direct else _GENITIVE if case == "genitive" else _DATIVE
    hundreds, rest = divmod(value, 100)
    words = [_HUNDREDS["nominative" if direct else case][hundreds]] if hundreds else []
    if rest >= 20:
        tens, rest = divmod(rest, 10)
        words.append((_TENS if direct else _OBLIQUE_TENS)[tens])
    if rest == 1 and gender == "feminine":
        words.append(
            {
                "nominative": "одна",
                "accusative": "одну",
                "genitive": "однієї",
                "dative": "одній",
            }[case]
        )
    elif rest == 1 and gender == "neuter" and direct:
        words.append("одне")
    elif rest == 2 and gender == "feminine" and direct:
        words.append("дві")
    elif rest:
        words.append(small[rest])
    return words


@dataclass(frozen=True, slots=True)
class UnitForms:
    direct: tuple[str, str, str]
    genitive: str
    dative: tuple[str, str]
    gender: Gender = "masculine"
    accusative: str | None = None
    suffix: str = ""

    def noun(self, value: int, case: Case) -> str:
        form = _count_form(value)
        if value == 0:
            name = self.direct[2]
        elif case == "genitive":
            name = self.genitive if form == 0 else self.direct[2]
        elif case == "dative":
            name = self.dative[form != 0]
        elif case == "accusative" and form == 0 and self.accusative is not None:
            name = self.accusative
        else:
            name = self.direct[form]
        return name + self.suffix


def _regular(stem: str, *, singular: str | None = None, suffix: str = "") -> UnitForms:
    return UnitForms(
        (singular or stem, stem + "и", stem + "ів"),
        stem + "а",
        (stem + "у", stem + "ам"),
        suffix=suffix,
    )


_THOUSAND = UnitForms(
    ("тисяча", "тисячі", "тисяч"),
    "тисячі",
    ("тисячі", "тисячам"),
    "feminine",
    "тисячу",
)
_SCALES = (_THOUSAND, _regular("мільйон"), _regular("мільярд"))
_UNITS = {
    "g": _regular("грам"),
    "kg": _regular("кілограм"),
    "mg": _regular("міліграм"),
    "t": UnitForms(("тонна", "тонни", "тонн"), "тонни", ("тонні", "тоннам"), "feminine", "тонну"),
    "mm": _regular("міліметр"),
    "cm": _regular("сантиметр"),
    "dm": _regular("дециметр"),
    "m": _regular("метр"),
    "km": _regular("кілометр"),
    "l": _regular("літр"),
    "ml": _regular("мілілітр"),
    "percent": _regular("відсотк", singular="відсоток"),
    "degree": _regular("градус"),
    "celsius": _regular("градус", suffix=" Цельсія"),
    "fahrenheit": _regular("градус", suffix=" Фаренгейта"),
    "kelvin": _regular("кельвін"),
    "km/h": _regular("кілометр", suffix=" на годину"),
    "m/s": _regular("метр", suffix=" за секунду"),
}


def cardinal(value: int, case: Case, gender: Gender = "masculine") -> str:
    if not 0 <= value < _LIMIT:
        raise UnavailableReading("CARDINAL_MAGNITUDE")
    if value == 0:
        return {"genitive": "нуля", "dative": "нулю"}.get(case, "нуль")

    words = []
    for place, scale in reversed(tuple(enumerate(_SCALES, start=1))):
        group, value = divmod(value, 1000**place)
        if group:
            if scale is not _THOUSAND or group != 1:
                # One scale group is grammatically inanimate, even for an animate referent.
                words.extend(_chunk(group, case, scale.gender))
            words.append(scale.noun(group, case))
    words.extend(_chunk(value, case, gender))
    return " ".join(words)


def digits(sequence: str) -> str:
    return " ".join(_NOMINATIVE[int(digit)] for digit in sequence)


def decimal_words(integer: str, fraction: str, case: Case) -> str:
    significant = integer.lstrip("0") or "0"
    if len(significant) > 12 or not 1 <= len(fraction) < len(_FRACTION_STEMS):
        raise UnavailableReading("DECIMAL_PRECISION_OR_MAGNITUDE")
    whole, numerator = int(significant), int(fraction)
    singular, plural = _FEMININE_ENDINGS[case]
    whole_name = "ціл" + (singular if _count_form(whole) == 0 else plural)
    fraction_name = _FRACTION_STEMS[len(fraction)] + (
        singular if _count_form(numerator) == 0 else plural
    )
    return " ".join(
        (
            cardinal(whole, case, "feminine"),
            whole_name,
            cardinal(numerator, case, "feminine"),
            fraction_name,
        )
    )


def unit_forms(unit: str) -> UnitForms:
    try:
        return _UNITS[unit]
    except KeyError as error:
        raise UnavailableReading("MEASURE_UNIT") from error
