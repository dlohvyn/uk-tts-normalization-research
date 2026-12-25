"""Discover per-rule regex matches on immutable original text.

The inventory is syntactic, not a set of validated semantic interpretations.
Python finditer enumerates non-overlapping matches within each rule.
"""
from dataclasses import dataclass
import re
from ..rule_contracts import CompiledRule
from ..registry import RuleConfigurationError


@dataclass(frozen=True)
class Candidate:
    index: int
    rule_order: int
    rule: CompiledRule
    match: re.Match[str]

    @property
    def start(self):
        return self.match.start()

    @property
    def end(self):
        return self.match.end()


def generate(text, rules):
    candidates = []
    for order, rule in enumerate(rules):
        for match in rule.regex.finditer(text):
            if match.start() == match.end():
                raise RuleConfigurationError(f'{rule.spec.id}: zero-width runtime match')
            candidates.append(Candidate(len(candidates), order, rule, match))
    return tuple(candidates)
