"""Duration and UAH currency word forms."""

from collections.abc import Mapping

from .numbers import Case, UnitForms, cardinal

DURATION_UNITS = {
    "day": UnitForms(("день", "дні", "днів"), "дня", ("дню", "дням")),
    "hour": UnitForms(
        ("година", "години", "годин"), "години", ("годині", "годинам"), "feminine", "годину"
    ),
    "minute": UnitForms(
        ("хвилина", "хвилини", "хвилин"), "хвилини", ("хвилині", "хвилинам"), "feminine", "хвилину"
    ),
    "second": UnitForms(
        ("секунда", "секунди", "секунд"), "секунди", ("секунді", "секундам"), "feminine", "секунду"
    ),
}
_HRYVNIA = UnitForms(
    ("гривня", "гривні", "гривень"), "гривні", ("гривні", "гривням"), "feminine", "гривню"
)
_KOPIYKA = UnitForms(
    ("копійка", "копійки", "копійок"), "копійки", ("копійці", "копійкам"), "feminine", "копійку"
)


def amount(value: int, unit: UnitForms, case: Case) -> str:
    return f"{cardinal(value, case, unit.gender)} {unit.noun(value, case)}"


def duration(attrs: Mapping, case: Case) -> str:
    return " ".join(amount(value, DURATION_UNITS[unit], case) for value, unit in attrs["parts"])


def money(attrs: Mapping, case: Case) -> str:
    major = amount(attrs["major"], _HRYVNIA, case)
    return f"{major} і {amount(attrs['minor'], _KOPIYKA, case)}" if attrs["minor"] else major
