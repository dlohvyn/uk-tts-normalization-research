"""Backwards-compatible numeric facade; decimal morphology is shared."""
from ..parsing.numeric import NumericValue
from .cardinal import cardinal, verbalize_cardinal
from .morphology import agreement
from .decimal import verbalize_decimal
from ..parsing.fraction import FractionValue
from .fraction import verbalize_fraction


def verbalize(value: NumericValue | FractionValue, gender='m'):
    if isinstance(value, FractionValue):
        return verbalize_fraction(value, gender=gender)
    if value.fractional_digits is None:
        return verbalize_cardinal(value, gender=gender)
    return verbalize_decimal(value)
