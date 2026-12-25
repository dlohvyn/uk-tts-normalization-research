"""Composition root: explicitly select rule modules for this baseline."""
from . import measure, decimal, cardinal
from ..registry import RuleRegistry

# This explicit registration list is the only composition-root edit needed
# for a new rule whose input is already recognized by the scanner.
RULES = (measure.RULE, decimal.RULE, cardinal.RULE)
DEFAULT_REGISTRY = RuleRegistry(RULES)
