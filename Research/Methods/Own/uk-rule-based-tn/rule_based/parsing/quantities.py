"""Structured simple quantities; unit identity is never inferred from its name."""
from dataclasses import dataclass
from .numeric import NumericValue, ParseError, parse_number
from .fraction import FractionValue, parse_fraction
from ..resources import UnitLexeme

@dataclass(frozen=True)
class Quantity:
    value: NumericValue | FractionValue
    unit: UnitLexeme
    alias: str

    def attributes(self):
        return {**self.value.attributes(), 'unit': self.unit.id, 'unit_alias': self.alias, 'unit_coverage': self.unit.coverage}


def parse_quantity(value, alias, locale, units):
    if alias not in units:
        raise ParseError('unknown_unit')
    return Quantity(parse_number(value, locale), units[alias], alias)


def parse_fraction_quantity(value, alias, locale, units):
    """Caller-confirmed fractional quantity; never infer date vs fraction."""
    if alias not in units:
        raise ParseError('unknown_unit')
    return Quantity(parse_fraction(value, locale), units[alias], alias)
