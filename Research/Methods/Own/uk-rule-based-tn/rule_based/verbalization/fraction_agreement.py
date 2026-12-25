"""Shared agreement for fractional numerator and substantivized adjective.

Candidate Ukrainian structural readings. Nominal zero and exact scale
multiples govern genitive plural; these oblique cases need expert review.
"""
from .morphology import Case, agreement
from .adjective import AdjectiveGrammar, inflect_adjective
from .ordinal import ordinal
from .cardinal import MAX_CARDINAL


def fractional_grammar(count: int, case: Case | str) -> AdjectiveGrammar:
    if type(count) is not int or not 0 <= count <= MAX_CARDINAL:
        raise ValueError('integer_out_of_scope')
    case = Case(case)
    if agreement(count) == 'one':
        return AdjectiveGrammar(case, 'f', 'singular', False)
    # Project's preferred -их reading for direct plural fractional forms.
    # Zero and exact scale multiples end in noun-like governing numerals.
    if case in (Case.NOM, Case.ACC) or count % 1000 == 0:
        case = Case.GEN
    return AdjectiveGrammar(case, None, 'plural', False)


def whole_form(count: int, case: Case | str) -> str:
    return inflect_adjective('ціл', 'hard', fractional_grammar(count, case))


def denominator_form(numerator: int, denominator: int, case: Case | str) -> str:
    if type(denominator) is not int or not 1 <= denominator <= MAX_CARDINAL:
        raise ValueError('denominator_out_of_scope')
    grammar = fractional_grammar(numerator, case)
    return ordinal(denominator, grammar.gender, case=grammar.case.value,
                   number=grammar.number, animate=grammar.animate)
