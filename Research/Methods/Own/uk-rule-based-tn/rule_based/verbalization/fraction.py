"""Fractional realization by composition, with explicit reading policy."""
from enum import Enum
from fractions import Fraction
from ..parsing.fraction import FractionValue
from ..fraction_patterns import FRACTIONS
from .cardinal import cardinal, sign_prefix
from .morphology import Case, Grammar
from .fraction_agreement import whole_form, denominator_form


class FractionMode(str, Enum):
    FRACTIONAL = 'FRACTIONAL'
    NATURAL = 'NATURAL'


class StructurePolicy(str, Enum):
    PRESERVE_STRUCTURE = 'PRESERVE_STRUCTURE'
    SIMPLIFY_VALUE = 'SIMPLIFY_VALUE'


def _natural(n, d, whole, grammar):
    case = grammar.case
    if whole is None:
        nouns = FRACTIONS['natural_nouns']
        # Only registered conventional lexical equivalents: 1/2, 1/3,
        # 2/3, 1/4, 2/4, 3/4. No inferred unit or scale.
        if not (str(d) in nouns and 1 <= n < d):
            raise ValueError('unsupported_natural_reading')
        paradigm = nouns[str(d)]['singular' if n == 1 else 'plural']
        noun = paradigm[list(Case).index(case)]
        if n == 1:
            return noun
        return cardinal(n, 'f', case=case, animate=False) + ' ' + noun
    if n != 1 or str(d) not in FRACTIONS['natural_mixed']:
        raise ValueError('unsupported_natural_reading')
    if grammar.gender is None:
        raise ValueError('unresolved_gender')
    if whole == 1 and d == 2:
        # Indeclinable, gender is selected from caller-supplied context.
        return 'півтори' if grammar.gender == 'f' else 'півтора'
    return (cardinal(whole, grammar.gender, case=case, animate=grammar.animate)
            + ' ' + FRACTIONS['natural_mixed'][str(d)])


def verbalize_fraction(value: FractionValue, *, case: Case | str = Case.NOM,
                       mode: FractionMode | str = FractionMode.FRACTIONAL,
                       policy: StructurePolicy | str = StructurePolicy.PRESERVE_STRUCTURE,
                       gender: str | None = None, animate: bool | None = None,
                       conjunction: bool = False) -> str:
    """Render a confirmed FRACTION without mutating its original components.

    Explicit SIMPLIFY_VALUE permits exact reduction of a common fraction or
    the fractional component of a mixed number. Integral simplification is
    deferred rather than mislabeled as FRACTIONAL. No automatic conversion
    of an improper fraction to a mixed number, or rounding/scale expansion.
    """
    if not isinstance(value, FractionValue):
        raise TypeError('expected_FractionValue')
    grammar = Grammar(case, gender, animate)
    case = grammar.case
    mode, policy = FractionMode(mode), StructurePolicy(policy)
    whole, n, d = value.integer_part, value.numerator, value.denominator
    if type(conjunction) is not bool or (conjunction and (whole is None or mode != FractionMode.FRACTIONAL)):
        raise ValueError('invalid_conjunction_option')
    sign = sign_prefix(value.sign)
    if policy == StructurePolicy.SIMPLIFY_VALUE:
        reduced = Fraction(n, d)
        n, d = reduced.numerator, reduced.denominator
        if d == 1:
            raise ValueError('unsupported_integral_simplification')
    if mode == FractionMode.NATURAL:
        return sign + _natural(n, d, whole, grammar)
    fraction = cardinal(n, 'f', case=case, animate=False) + ' ' + denominator_form(n, d, case)
    if whole is None:
        return sign + fraction
    joiner = ' і ' if conjunction else ' '
    return (sign + cardinal(whole, 'f', case=case, animate=False) + ' '
            + whole_form(whole, case) + joiner + fraction)
