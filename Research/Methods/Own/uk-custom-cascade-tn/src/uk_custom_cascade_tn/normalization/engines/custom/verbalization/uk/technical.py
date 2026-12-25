"""Spell technical identifiers, telephone numbers, and electronic addresses."""

import re
from collections.abc import Mapping

from ...semantics import UKRAINIAN_UPPERCASE
from ...semantics.literals import SYMBOLS
from .numbers import cardinal, digits

UK_NAMES = dict(
    zip(
        UKRAINIAN_UPPERCASE,
        [
            "а",
            "бе",
            "ве",
            "ге",
            "ґе",
            "де",
            "е",
            "є",
            "же",
            "зе",
            "и",
            "і",
            "ї",
            "йот",
            "ка",
            "ел",
            "ем",
            "ен",
            "о",
            "пе",
            "ер",
            "ес",
            "те",
            "у",
            "еф",
            "ха",
            "це",
            "че",
            "ша",
            "ща",
            "м’який знак",
            "ю",
            "я",
        ],
        strict=True,
    )
)
_LATIN_NAMES = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        [
            "ей",
            "бі",
            "сі",
            "ді",
            "і",
            "еф",
            "джі",
            "ейч",
            "ай",
            "джей",
            "кей",
            "ел",
            "ем",
            "ен",
            "оу",
            "пі",
            "к’ю",
            "ар",
            "ес",
            "ті",
            "ю",
            "ві",
            "дабл-ю",
            "екс",
            "вай",
            "зед",
        ],
        strict=True,
    )
)
_HOST_WORDS = {
    "com": "ком",
    "example": "іґземпл",
    "info": "інфо",
    "org": "орг",
    "net": "нет",
    "ua": "ю ей",
    "gov": "ґов",
    "edu": "еду",
}
_URL_WORDS = {**_HOST_WORDS, "help": "хелп"}
_WEB_SYMBOLS = {
    "//": "дві скісні риски",
    "::": "подвійна двокрапка",
    "%": "знак відсотка",
    "&": "амперсанд",
    ";": "крапка з комою",
    "~": "тильда",
    "$": "знак долара",
    "(": "відкрита кругла дужка",
    ")": "закрита кругла дужка",
    "'": "апостроф",
}


def _spell(text: str) -> str:
    names = _LATIN_NAMES | UK_NAMES
    return " ".join(
        digits(char)
        if char.isascii() and char.isdigit()
        else (names[char.upper()] if char.isalpha() else SYMBOLS[char])
        for char in text
    )


def electronic(attrs: Mapping) -> str:
    value = attrs["value"]
    if attrs["kind"] == "ipv4":
        return " крапка ".join(cardinal(int(part), "nominative") for part in value.split("."))
    if attrs["kind"] in ("url", "ipv6"):
        words = _URL_WORDS if attrs["kind"] == "url" else {}
        return " ".join(
            words.get(token.lower()) or _WEB_SYMBOLS.get(token) or _spell(token)
            for token in re.findall(r"//|::|[A-Za-z]+|[^A-Za-z]", value)
        )
    return " ".join(
        _HOST_WORDS[token.lower()] if token.lower() in _HOST_WORDS else _spell(token)
        for token in re.findall(r"[A-Za-z]+|[^A-Za-z]", value)
    )


def identifier(attrs: Mapping) -> str:
    return _spell(attrs["code"])


def letters(attrs: Mapping) -> str:
    return _spell(attrs["letters"])


def telephone(attrs: Mapping) -> str:
    prefix = "плюс " if attrs.get("international", True) else ""
    extension = " додатковий " + digits(attrs["extension"]) if attrs.get("extension") else ""
    return prefix + digits(attrs["digits"]) + extension
