"""Abbreviation, spelling and explicit literal candidate rules."""

import re

from ....span_detection.catalog_rules.languages.uk_literals import explicit_letter_label
from . import HORIZONTAL_SPACE as SPACE
from . import UKRAINIAN_UPPERCASE as _UK
from . import Reading

_INITIALS = re.compile(rf"[{_UK}]\.(?:{SPACE}*[{_UK}]\.){{0,2}}|[A-Z]\.(?:{SPACE}*[A-Z]\.){{0,2}}")
_SYMBOL_CUE = re.compile(
    rf"\b(?:символ|знак|клавішу|роздільник|натисніть|введіть|вставте|виберіть|запишіть)"
    rf"{SPACE}*[:—–-]?{SPACE}*$",
    re.IGNORECASE,
)

ABBREVIATIONS = {
    "див.": "дивись",
    "пор.": "порівняй",
    "рис.": "рисунок",
    "табл.": "таблиця",
    "стор.": "сторінка",
    "проф.": "професор",
    "доц.": "доцент",
    "асист.": "асистент",
    "прим.": "примітка",
    "абз.": "абзац",
    "бібліогр.": "бібліографічний",
    "вип.": "випуск",
    "дир.": "директор",
    "зав.": "завідувач",
    "заст.": "заступник",
    "ім.": "імені",
    "напр.": "наприклад",
    "обл.": "область",
    "підп.": "підпункт",
    "розд.": "розділ",
    "тел.": "телефон",
}
ACRONYMS = frozenset(
    [
        "ВМС",
        "ДНК",
        "ДСНС",
        "ДСТУ",
        "ЄС",
        "ЗВО",
        "ЗНО",
        "ЗСУ",
        "МВС",
        "МЗС",
        "МОН",
        "НБУ",
        "ОДА",
        "ООН",
        "РНК",
        "СБУ",
        "США",
        "ЦВК",
        "API",
        "CPU",
        "CSS",
        "FAQ",
        "GPU",
        "GTIN",
        "HTML",
        "HTTP",
        "LLM",
        "NLP",
        "PDF",
        "SLM",
        "SQL",
        "TTS",
        "URL",
        "USB",
    ]
)
SYMBOLS = {
    "+": "плюс",
    "-": "дефіс",
    "‑": "дефіс",
    "−": "мінус",
    "=": "дорівнює",
    "#": "решітка",
    "@": "ет",
    ".": "крапка",
    ",": "кома",
    ":": "двокрапка",
    "/": "скісна риска",
    "\\": "зворотна скісна риска",
    "_": "нижнє підкреслення",
    "*": "зірочка",
    "%": "відсоток",
    "№": "номер",
    "?": "знак питання",
    "!": "знак оклику",
    "©": "знак авторського права",
}


def read(surface: str, prefix: str, suffix: str) -> Reading | None:
    if (
        surface in ACRONYMS
        or _INITIALS.fullmatch(surface)
        or explicit_letter_label(surface, prefix)
    ):
        return "LETTERS", {
            "letters": "".join(letter for letter in surface.upper() if letter.isalpha())
        }
    if surface.lower() in ABBREVIATIONS:
        return "ABBREVIATION", {"abbreviation": surface.lower()}
    quoted = (prefix[-1:], suffix[:1]) in {("«", "»"), ("“", "”"), ('"', '"'), ("„", "“")}
    if (
        0 < len(surface) <= 8
        and all(symbol in SYMBOLS for symbol in surface)
        and (quoted or _SYMBOL_CUE.search(prefix))
    ):
        return "VERBATIM", {"symbols": surface}
    return None
