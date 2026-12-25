"""Contextual readings for abbreviations and named symbols."""

import re
from collections.abc import Mapping

from ...semantics import HORIZONTAL_SPACE as SPACE
from ...semantics.literals import ABBREVIATIONS, SYMBOLS
from .agreement import GENITIVE_CUE

_LOCATIVE = re.compile(rf"\b(?:у|в|на){SPACE}*$", re.IGNORECASE)
_SYMBOL_ACCUSATIVE = re.compile(
    r'\b(?:натисніть|введіть|вставте|виберіть|запишіть)[ \t]+[«“"]?$',
    re.IGNORECASE,
)
_ABBREVIATION_GENITIVE = {
    "рис.": "рисунка",
    "табл.": "таблиці",
    "стор.": "сторінки",
    "проф.": "професора",
    "доц.": "доцента",
    "асист.": "асистента",
    "прим.": "примітки",
    "абз.": "абзацу",
    "вип.": "випуску",
    "дир.": "директора",
    "зав.": "завідувача",
    "заст.": "заступника",
    "обл.": "області",
    "підп.": "підпункту",
    "розд.": "розділу",
}
_ABBREVIATION_LOCATIVE = {
    "рис.": "рисунку",
    "табл.": "таблиці",
    "стор.": "сторінці",
    "абз.": "абзаці",
    "вип.": "випуску",
    "обл.": "області",
    "підп.": "підпункті",
    "розд.": "розділі",
}


def abbreviation(attrs: Mapping, surface: str, prefix: str) -> str:
    abbreviation = attrs["abbreviation"]
    words = ABBREVIATIONS[abbreviation]
    if GENITIVE_CUE.search(prefix):
        words = _ABBREVIATION_GENITIVE.get(abbreviation, words)
    elif _LOCATIVE.search(prefix):
        words = _ABBREVIATION_LOCATIVE.get(abbreviation, words)
    return words.capitalize() if surface[0].isupper() else words


def verbatim(attrs: Mapping, prefix: str) -> str:
    if attrs["symbols"] in ("#", "*") and _SYMBOL_ACCUSATIVE.search(prefix):
        return {"#": "решітку", "*": "зірочку"}[attrs["symbols"]]
    return " ".join(SYMBOLS[symbol] for symbol in attrs["symbols"])
