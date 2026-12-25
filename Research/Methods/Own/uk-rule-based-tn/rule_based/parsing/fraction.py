"""Exact FRACTION parsing for a caller-confirmed span; not a class detector."""
from dataclasses import dataclass
from fractions import Fraction
import re
from ..fraction_patterns import FRACTIONS, fraction_families
from ..locales import Locale
from .numeric import ParseError, MAX_INTEGER_DIGITS

MAX_COMPONENT = 10 ** MAX_INTEGER_DIGITS - 1
_SUP_TRANSLATION = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')
_SUB_TRANSLATION = str.maketrans('₀₁₂₃₄₅₆₇₈₉', '0123456789')
_FAMILIES = tuple((name,re.compile(pattern)) for name,pattern in fraction_families(capture_groups=True))

def _component(raw: str) -> int:
    # Open methodology questions: no grouped/padded components in this prototype.
    if len(raw) > MAX_INTEGER_DIGITS:
        raise ParseError('fraction_component_out_of_scope')
    if len(raw) > 1 and raw.startswith('0'):
        raise ParseError('fraction_leading_zero_unresolved')
    return int(raw)


@dataclass(frozen=True)
class FractionValue:
    numerator: int
    denominator: int
    integer_part: int | None = None
    sign: str = ''
    original: str | None = None
    fraction_separator: str | None = None
    mixed_separator: str | None = None
    notation: str = 'ordinary'

    def __post_init__(self):
        for v in (self.numerator, self.denominator, self.integer_part):
            if v is not None and (type(v) is not int or not 0 <= v <= MAX_COMPONENT):
                raise ParseError('fraction_component_out_of_scope')
        if self.numerator is None or self.denominator is None:
            raise ParseError('missing_fraction_component')
        if self.denominator == 0:
            raise ParseError('zero_denominator')
        if self.integer_part is not None and (self.integer_part == 0 or not 0 < self.numerator < self.denominator):
            raise ParseError('nonstandard_mixed_number')
        if self.sign not in ('', '+', '-', '−'):
            raise ParseError('invalid_numeric_sign')
        if self.notation not in ('ordinary', 'vulgar', 'typographic'):
            raise ParseError('invalid_fraction_notation')

    @property
    def exact(self) -> Fraction:
        magnitude = Fraction(self.integer_part or 0) + Fraction(self.numerator, self.denominator)
        return -magnitude if self.sign in ('-', '−') else magnitude

    @property
    def number_type(self):
        return 'FRACTION'

    def attributes(self):
        return {'number_type': self.number_type, 'integer_part': self.integer_part,
                'numerator': self.numerator, 'denominator': self.denominator,
                'sign': self.sign, 'original_numeric': self.original,
                'fraction_separator': self.fraction_separator,
                'mixed_separator': self.mixed_separator, 'notation': self.notation,
                'semantic_value': str(self.exact)}


def parse_fraction(text: str, locale: Locale) -> FractionValue:
    """Parse an already classified simple fraction. All three input locales
    share this subset; scale, range and contextual disambiguation are deferred.
    """
    if not isinstance(locale, Locale):
        raise TypeError('expected_Locale')
    for notation, pattern in _FAMILIES:
        m = pattern.fullmatch(text)
        if m is None:
            continue
        g = m.groupdict()
        whole = None if g['whole'] is None else _component(g['whole'])
        if notation == 'vulgar':
            num, den = FRACTIONS['vulgar_fractions'][g['symbol']]
        else:
            num = _component(g['num'].translate(_SUP_TRANSLATION))
            den = _component(g['den'].translate(_SUB_TRANSLATION))
        return FractionValue(num, den, whole, g['sign'] or '', text,
                             g.get('slash'), g['mixed'], notation)
    raise ParseError('invalid_or_unsupported_fraction_format')
