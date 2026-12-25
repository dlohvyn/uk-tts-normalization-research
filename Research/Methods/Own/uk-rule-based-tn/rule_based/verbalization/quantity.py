"""Shared number–noun realization. Explicit case, no context inference.

Default fractional reading keeps the noun in genitive singular. No currency
conversion, temporal carry, unit conversion or automatic policy selection.
"""
from fractions import Fraction
from ..resources import UnitLexeme
from ..resources.nouns import NounLexeme
from ..parsing.numeric import NumericValue
from ..parsing.fraction import FractionValue
from .cardinal import cardinal, verbalize_cardinal, MAX_CARDINAL
from .decimal import verbalize_decimal, DecimalMode, PrecisionPolicy
from .fraction import verbalize_fraction, FractionMode, StructurePolicy
from .morphology import Case, agreement


def _noun(lexeme):
    if isinstance(lexeme, UnitLexeme):
        if lexeme.noun is None:
            return NounLexeme(lexeme.id, lexeme.gender, lexeme.forms)
        return lexeme.noun
    if not isinstance(lexeme, NounLexeme):
        raise TypeError('expected_noun_lexeme')
    return lexeme


def cardinal_noun_features(n, case=Case.NOM, *, animate=False):
    """Return (number, case) for a counted noun, not for the numeral itself.

    Zero and exact multiples of 1000 use noun-like government; these forms
    are candidate readings pending independent linguistic review.
    """
    if type(n) is not int or not 0 <= n <= MAX_CARDINAL:
        raise ValueError('integer_out_of_scope')
    case = Case(case)
    if type(animate) is not bool:
        raise ValueError('invalid_animacy')
    group = agreement(n)
    if n % 1000 == 0:
        return 'plural', Case.GEN
    if group == 'one':
        return 'singular', case
    if case == Case.NOM or (case == Case.ACC and not animate):
        return 'plural', Case.GEN if group == 'many' else Case.NOM
    if case == Case.ACC and animate:
        return 'plural', Case.GEN
    return 'plural', case


def cardinal_noun_form(n, lexeme, case=Case.NOM):
    noun = _noun(lexeme)
    number, noun_case = cardinal_noun_features(n, case, animate=noun.animate)
    return noun.form(number, noun_case.value)


def verbalize_count(n, lexeme, *, case=Case.NOM):
    """A nonnegative cardinal magnitude and its already identified noun."""
    noun = _noun(lexeme)
    case = Case(case)
    return (cardinal(n, noun.gender, case=case, animate=noun.animate)
            + ' ' + cardinal_noun_form(n, noun, case))


def _natural_dependent(value, noun, case, policy):
    """Select government from the chosen natural construction, not its value alone."""
    n, d, whole = value.numerator, value.denominator, value.integer_part
    if policy == StructurePolicy.SIMPLIFY_VALUE:
        reduced = Fraction(n,d)
        n,d = reduced.numerator,reduced.denominator
    # Explicitly restrict the case of the unit following півтора/півтори.
    # Methodology leaves its contextual behavior open in oblique cases.
    if whole == 1 and n == 1 and d == 2:
        if case not in (Case.NOM, Case.ACC):
            raise ValueError('unresolved_natural_unit_case')
        return noun.form('singular', 'genitive')
    if whole is not None:
        return cardinal_noun_form(whole,noun,case)
    return noun.form('singular','genitive')


def verbalize_quantity(value, lexeme, *, case=Case.NOM, mode=None, policy=None,
                       conjunction=False):
    """Render a confirmed CARDINAL/DECIMAL/FRACTION plus known noun.

    No inference of class, grammatical case, or reading policy. The default
    for a decimal or fraction is structure/precision-preserving FRACTIONAL.
    NATURAL decimal half constructions require SIMPLIFY_VALUE explicitly.
    """
    noun = _noun(lexeme)
    case = Case(case)
    if type(conjunction) is not bool:
        raise ValueError('invalid_conjunction_option')
    if isinstance(value, NumericValue):
        if value.fractional_digits is None:
            if mode not in (None, 'CARDINAL') or policy is not None or conjunction:
                raise ValueError('invalid_cardinal_options')
            return (verbalize_cardinal(value, case=case, gender=noun.gender, animate=noun.animate)
                    + ' ' + cardinal_noun_form(value.integer,noun,case))
        mode = DecimalMode.FRACTIONAL if mode is None else DecimalMode(mode)
        policy = PrecisionPolicy.PRESERVE_PRECISION if policy is None else PrecisionPolicy(policy)
        # Delegate input validation to decimal module before any special natural
        # realization. For general half quantities validate via FRACTIONAL first.
        if mode == DecimalMode.NATURAL:
            if conjunction:
                raise ValueError('invalid_conjunction_option')
            if policy != PrecisionPolicy.SIMPLIFY_VALUE:
                raise ValueError('natural_requires_simplify_value')
            verbalize_decimal(value,case=case)
            if value.fractional_digits.rstrip('0') != '5':
                raise ValueError('unsupported_natural_reading')
            fraction = FractionValue(1,2,value.integer or None,value.sign)
            return verbalize_quantity(fraction,noun,case=case,mode='NATURAL')
        spoken = verbalize_decimal(value,case=case,mode=mode,policy=policy,
                                   gender=noun.gender,animate=noun.animate,conjunction=conjunction)
        if mode == DecimalMode.FRACTIONAL and policy == PrecisionPolicy.SIMPLIFY_VALUE and not value.fractional_digits.rstrip('0'):
            form = cardinal_noun_form(value.integer,noun,case)
        else:
            # SEPARATOR_BASED is provisional in the methodology; explicit only.
            form = noun.form('singular','genitive')
        return spoken+' '+form
    if isinstance(value,FractionValue):
        mode = FractionMode.FRACTIONAL if mode is None else FractionMode(mode)
        policy = StructurePolicy.PRESERVE_STRUCTURE if policy is None else StructurePolicy(policy)
        spoken = verbalize_fraction(value,case=case,mode=mode,policy=policy,
                                    gender=noun.gender,animate=noun.animate,conjunction=conjunction)
        form = (_natural_dependent(value,noun,case,policy) if mode == FractionMode.NATURAL
                else noun.form('singular','genitive'))
        return spoken+' '+form
    raise TypeError('expected_numeric_or_fraction_value')
