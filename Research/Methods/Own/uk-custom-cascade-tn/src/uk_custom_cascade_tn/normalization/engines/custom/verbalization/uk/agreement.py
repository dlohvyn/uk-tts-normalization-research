"""Local Ukrainian grammatical agreement for spoken forms."""

import re
from dataclasses import dataclass

from ...semantics import HORIZONTAL_SPACE as SPACE
from .numbers import Case, Gender, UnavailableReading

GENITIVE_CUE = re.compile(
    rf"\b(?:для|від|до|без|після|біля|впродовж|протягом){SPACE}*$", re.IGNORECASE
)
_BEFORE = re.compile(r"([^\W\d_]+)[ \t\u00a0\u202f]+$")
_AFTER = re.compile(r"[ \t\u00a0\u202f]+([^\W\d_]+)")
_GENITIVE = frozenset(
    {"до", "від", "без", "після", "близько", "бракує", "для", "біля", "впродовж", "протягом"}
)
_DATIVE = frozenset(
    {
        "дорівнює",
        "дорівнюють",
        "подякували",
        "подякував",
        "подякувала",
        "допоміг",
        "допомогла",
        "допомогли",
        "завдяки",
    }
)
_ACCUSATIVE = frozenset({"на", "понад", "через", "за"})
_AMBIGUOUS_CASE = frozenset({"з", "із", "зі", "між", "перед", "під", "над", "при"})
_FEMININE = frozenset(
    {
        "книга",
        "книги",
        "книгу",
        "книг",
        "заявка",
        "заявки",
        "заявку",
        "заявок",
        "тонна",
        "тонни",
        "тонну",
        "тонн",
        "година",
        "години",
        "годину",
        "годин",
    }
)
_NEUTER = frozenset({"місце", "місця", "місць", "слово", "слова", "слів", "вікно", "вікна"})


@dataclass(frozen=True, slots=True)
class Grammar:
    case: Case
    gender: Gender = "masculine"
    default_form: bool = False
    external_from: bool = False


def grammar_for(text: str, start: int, end: int, is_range: bool) -> Grammar:
    before = _BEFORE.search(text[max(0, start - 40) : start].casefold())
    left = before[1] if before is not None else ""
    after = _AFTER.match(text[end : end + 40].casefold())
    right = after[1] if after is not None else ""
    if is_range:
        if left == "від" or left in {"з", "із", "зі"}:
            return Grammar("genitive", external_from=True)
        if left in _GENITIVE or left in _DATIVE or left in _ACCUSATIVE or left in _AMBIGUOUS_CASE:
            raise UnavailableReading("RANGE_CASE")
        return Grammar("genitive")
    if left in _GENITIVE or (left in {"з", "із", "зі"} and right == "до"):
        case = "genitive"
    elif left in _DATIVE:
        case = "dative"
    elif left in _ACCUSATIVE:
        case = "accusative"
    elif left in _AMBIGUOUS_CASE:
        raise UnavailableReading("GRAMMATICAL_CASE")
    else:
        case = "nominative"
    gender = "feminine" if right in _FEMININE else "neuter" if right in _NEUTER else "masculine"
    return Grammar(case, gender, default_form=case == "nominative")
