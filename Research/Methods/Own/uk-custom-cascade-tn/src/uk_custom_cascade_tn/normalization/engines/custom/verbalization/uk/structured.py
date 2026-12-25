"""Dispatch validated structured readings to their Ukrainian grammar."""

from collections.abc import Mapping

from . import address, literals, mathematics, quantities, technical, temporal
from .numbers import Case, UnavailableReading


def verbalize_structure(
    class_id: str, attrs: Mapping, surface: str, prefix: str, suffix: str, case: Case
) -> str:
    match class_id:
        case "ABBREVIATION":
            return literals.abbreviation(attrs, surface, prefix)
        case "ADDRESS":
            return address.address(attrs, surface)
        case "DATE":
            return temporal.date(attrs, prefix, suffix)
        case "DURATION":
            return quantities.duration(attrs, case)
        case "ELECTRONIC":
            return technical.electronic(attrs)
        case "FRACTION":
            return mathematics.fraction(attrs, case)
        case "IDENTIFIER":
            return technical.identifier(attrs)
        case "LETTERS":
            return technical.letters(attrs)
        case "MATH":
            return mathematics.expression(attrs)
        case "MONEY":
            return quantities.money(attrs, case)
        case "ORDINAL":
            return temporal.written_ordinal(attrs)
        case "TELEPHONE":
            return technical.telephone(attrs)
        case "TIME":
            return temporal.time(attrs, prefix)
        case "VERBATIM":
            return literals.verbatim(attrs, prefix)
        case _:
            raise UnavailableReading("VERBALIZATION_CLASS")
