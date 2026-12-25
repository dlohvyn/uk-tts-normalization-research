from ..verbalization.decimal import verbalize_decimal
from ..rule_contracts import RuleSpec
from ..patterns import SIGN, optional, decimal
from ..parsing.numeric import parse_number
from ..verbalization.numeric import verbalize

ID = 'DECIMAL.explicit_precision'

def pattern(locale, units):
    return optional(SIGN) + decimal(locale)

def parse(match, locale, units):
    return parse_number(match[0], locale)

def render(value):
    return verbalize(value)


def contextual_render(value, grammar):
    return verbalize_decimal(value, case=grammar.case)

RULE = RuleSpec(ID, 'DECIMAL', 200, pattern, parse, render, contextual_render)
