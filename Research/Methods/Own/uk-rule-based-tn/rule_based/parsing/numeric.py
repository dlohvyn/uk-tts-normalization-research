"""Exact lexical parsing, independent of contextual classification/reading policy."""
from dataclasses import dataclass
from decimal import Decimal
import re
from .. import patterns
from ..locales import Locale

MAX_INTEGER_DIGITS = 15  # prototype envelope: through trillions, not a methodological limit
MAX_FRACTION_DIGITS = 4
MAX_CORE_FRACTION_DIGITS = 6  # experimental explicit Core extension


class ParseError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class NumericValue:
    integer: int  # magnitude, never signed
    sign: str = ''
    fractional_digits: str | None = None
    grouping_separator: str | None = None

    original: str | None = None
    decimal_separator: str | None = None

    @property
    def scale(self):
        return len(self.fractional_digits or '')

    @property
    def canonical(self):
        sign = '-' if self.sign in ('-', '−') else '+' if self.sign == '+' else ''
        return sign + str(self.integer) + ('.' + self.fractional_digits if self.fractional_digits is not None else '')

    @property
    def exact(self):
        return Decimal(self.canonical)

    @property
    def number_type(self):
        return 'DECIMAL' if self.fractional_digits is not None else 'CARDINAL'

    def attributes(self):
        return {'number_type': self.number_type, 'value': self.canonical,
                'scale': self.scale, 'sign': self.sign,
                'grouping_separator': self.grouping_separator,
                'decimal_separator': self.decimal_separator, 'original_numeric': self.original}


def parse_number(text: str, locale: Locale, *, max_fraction_digits: int = MAX_FRACTION_DIGITS) -> NumericValue:
    if type(max_fraction_digits) is not int or not 1 <= max_fraction_digits <= MAX_CORE_FRACTION_DIGITS:
        raise ValueError("invalid_fraction_precision_limit")
    if not re.fullmatch(patterns.number(locale), text):
        raise ParseError('invalid_numeric_format')
    sign = text[0] if text[0] in '+-−' else ''
    raw = text[len(sign):]
    whole, sep, fraction = raw.partition(locale.decimal)
    group = next((g for g in locale.grouping if g in whole), None)
    if group is not None:
        whole = whole.replace(group, '')
    if len(whole) > 1 and whole.startswith('0'):
        raise ParseError('leading_zero_or_digit_sequence')
    if len(whole) > MAX_INTEGER_DIGITS:
        raise ParseError('integer_out_of_scope')
    if sep and len(fraction) > max_fraction_digits:
        raise ParseError('precision_out_of_scope')
    return NumericValue(int(whole), sign, fraction if sep else None, group, text, sep or None)
