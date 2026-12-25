"""Explicit, immutable rule registration and per-configuration compilation."""
from dataclasses import dataclass
import re
from .rule_contracts import RuleSpec, CompiledRule, UnitRegistry
from .locales import Locale


class RuleConfigurationError(ValueError):
    """A broken rule configuration is not an unresolved input span."""


@dataclass(frozen=True)
class RuleRegistry:
    rules: tuple[RuleSpec, ...] = ()

    def __post_init__(self):
        rules = tuple(self.rules)
        seen = set()
        for rule in rules:
            if not isinstance(rule, RuleSpec):
                raise TypeError('registry requires RuleSpec instances')
            if rule.id in seen:
                raise RuleConfigurationError(f'duplicate rule id: {rule.id}')
            seen.add(rule.id)
        object.__setattr__(self, 'rules', rules)

    def with_rule(self, rule: RuleSpec) -> 'RuleRegistry':
        return RuleRegistry((*self.rules, rule))

    def without(self, rule_id: str) -> 'RuleRegistry':
        if not any(rule.id == rule_id for rule in self.rules):
            raise KeyError(rule_id)
        return RuleRegistry(tuple(rule for rule in self.rules if rule.id != rule_id))

    def ordered(self) -> tuple[RuleSpec, ...]:
        # Stable sort: descending priority, declaration order for ties.
        return tuple(sorted(self.rules, key=lambda rule: -rule.priority))

    def compile(self, locale: Locale, units: UnitRegistry) -> tuple[CompiledRule, ...]:
        compiled = []
        for rule in self.ordered():
            try:
                pattern = rule.pattern(locale, units)
                if not isinstance(pattern, str):
                    raise TypeError('pattern builder must return str')
                regex = re.compile(pattern)
                if regex.fullmatch('') is not None:
                    raise ValueError('pattern accepts empty input')
            except (ValueError, TypeError, re.error) as exc:
                raise RuleConfigurationError(f'{rule.id}: {exc}') from exc
            compiled.append(CompiledRule(rule, regex))
        return tuple(compiled)
