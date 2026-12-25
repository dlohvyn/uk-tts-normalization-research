from ..verbalization.cardinal import verbalize_cardinal
from ..rule_contracts import RuleSpec
from ..patterns import SIGN, optional, integer
from ..parsing.numeric import parse_number
from ..verbalization.numeric import verbalize

ID = 'CARDINAL.basic'

def pattern(locale, units):
    return optional(SIGN) + integer(locale)

def parse(match, locale, units):
    return parse_number(match[0], locale)

def render(value):
    return verbalize(value)


def contextual_render(value, grammar):
    return verbalize_cardinal(value, case=grammar.case, gender=grammar.gender, animate=grammar.animate)

RULE = RuleSpec(ID, 'CARDINAL', 100, pattern, parse, render, contextual_render)
