"""Decimal realization; explicit grammar and policy, no contextual inference."""
from enum import Enum
import re
from ..parsing.numeric import NumericValue, MAX_FRACTION_DIGITS, MAX_CORE_FRACTION_DIGITS
from .cardinal import cardinal, sign_prefix, MAX_CARDINAL
from .morphology import Case, Grammar
from .fraction_agreement import whole_form, denominator_form
from ..parsing.digit import parse_digit
from .digit import verbalize_digit


class DecimalMode(str, Enum):
    FRACTIONAL = 'FRACTIONAL'
    SEPARATOR_BASED = 'SEPARATOR_BASED'
    NATURAL = 'NATURAL'


class PrecisionPolicy(str, Enum):
    PRESERVE_PRECISION = 'PRESERVE_PRECISION'
    SIMPLIFY_VALUE = 'SIMPLIFY_VALUE'


def verbalize_decimal(value: NumericValue, *, case: Case | str = Case.NOM,
                      mode: DecimalMode | str = DecimalMode.FRACTIONAL,
                      policy: PrecisionPolicy | str = PrecisionPolicy.PRESERVE_PRECISION,
                      conjunction: bool = False, gender: str | None = None,
                      animate: bool | None = None,
                      max_fraction_digits: int = MAX_FRACTION_DIGITS) -> str:
    """Render a parsed, standalone decimal with caller-supplied features.

    FRACTIONAL uses internal feminine agreement irrespective of external gender.
    SEPARATOR_BASED uses Ukrainian 'кома' and individual digits (nominative only).
    NATURAL is deliberately limited to explicitly licensed 1.5 equivalents.
    SIMPLIFY_VALUE is opt-in; it can trim zeros or render an integral value.
    This is not a class detector; unit/scale/range grammar remains separate.
    """
    if not isinstance(value, NumericValue):
        raise TypeError('expected_NumericValue')
    digits = value.fractional_digits
    if digits is None:
        raise ValueError('expected_decimal_value')
    if not isinstance(digits, str) or re.fullmatch(r'[0-9]+', digits) is None:
        raise ValueError('invalid_fractional_digits')
    if type(max_fraction_digits) is not int or not 1 <= max_fraction_digits <= MAX_CORE_FRACTION_DIGITS:
        raise ValueError("invalid_fraction_precision_limit")
    if len(digits) > max_fraction_digits:
        raise ValueError('precision_out_of_scope')
    if type(value.integer) is not int or not 0 <= value.integer <= MAX_CARDINAL:
        raise ValueError('integer_out_of_scope')
    sign = sign_prefix(value.sign)
    grammar = Grammar(case, gender, animate)
    case = grammar.case
    mode, policy = DecimalMode(mode), PrecisionPolicy(policy)
    if type(conjunction) is not bool or (conjunction and mode != DecimalMode.FRACTIONAL):
        raise ValueError('invalid_conjunction_option')
    if mode == DecimalMode.NATURAL:
        if policy != PrecisionPolicy.SIMPLIFY_VALUE:
            raise ValueError('natural_requires_simplify_value')
        if value.integer != 1 or digits.rstrip('0') != '5':
            raise ValueError('unsupported_natural_reading')
        if gender is None:
            raise ValueError('unresolved_gender')
        return sign + ('півтори' if gender == 'f' else 'півтора')
    if mode == DecimalMode.SEPARATOR_BASED:
        if case != Case.NOM:
            raise ValueError('unsupported_separator_case')
        if policy != PrecisionPolicy.PRESERVE_PRECISION:
            raise ValueError('unsupported_separator_policy')
        return sign + cardinal(value.integer) + ' кома ' + verbalize_digit(parse_digit(digits))
    if policy == PrecisionPolicy.SIMPLIFY_VALUE:
        digits = digits.rstrip('0')
        if not digits:
            # A semantic integral reading does not change the original DECIMAL class.
            return sign + cardinal(value.integer, gender, case=case, animate=animate)
    numerator = int(digits)
    whole = cardinal(value.integer, 'f', case=case, animate=False)
    fraction = cardinal(numerator, 'f', case=case, animate=False)
    joiner = ' і ' if conjunction else ' '
    return (sign + whole + ' ' + whole_form(value.integer, case) + joiner
            + fraction + ' ' + denominator_form(numerator, 10 ** len(digits), case))
