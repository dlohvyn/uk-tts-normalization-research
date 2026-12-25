from ..rule_contracts import RuleSpec
from ..patterns import measure
from ..parsing.quantities import parse_quantity
from ..verbalization.quantity import verbalize_quantity

ID = 'MEASURE.simple_quantity'

def pattern(locale, units):
    return measure(locale, (alias for alias, unit in units.items() if unit.category == "measurement"))

def parse(match, locale, units):
    return parse_quantity(match['value'], match['unit'], locale, units)

def render(quantity):
    return verbalize_quantity(quantity.value, quantity.unit)


def contextual_render(value, grammar):
    return verbalize_quantity(value.value, value.unit, case=grammar.case)

RULE = RuleSpec(ID, 'MEASURE', 300, pattern, parse, render, contextual_render)
