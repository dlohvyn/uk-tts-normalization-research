"""Internal rule contract, independent of the execution strategy."""
from dataclasses import dataclass
from collections.abc import Callable, Mapping
from typing import Protocol, Any
import re
from .locales import Locale
from .resources import UnitLexeme

# TN-CLASSES.md, methodological baseline v1.0. Auxiliary labels are not rules.
CORE_CLASSES = frozenset({
    'CARDINAL', 'ORDINAL', 'DECIMAL', 'FRACTION', 'DIGIT', 'MONEY',
    'MEASURE', 'DATE', 'TIME', 'DURATION', 'ABBREVIATION', 'LETTERS', 'SYMBOL',
})


class ParsedValue(Protocol):
    def attributes(self) -> dict: ...


UnitRegistry = Mapping[str, UnitLexeme]
PatternBuilder = Callable[[Locale, UnitRegistry], str]
# A heterogeneous registry erases the concrete value type at the dispatch boundary.
Parser = Callable[[re.Match[str], Locale, UnitRegistry], ParsedValue]
Renderer = Callable[[Any], str]


@dataclass(frozen=True)
class RuleSpec:
    id: str
    semiotic_class: str
    priority: int
    pattern: PatternBuilder
    parse: Parser
    render: Renderer
    contextual_render: Callable[[Any, Any], str] | None = None

    def __post_init__(self):
        if self.semiotic_class not in CORE_CLASSES:
            raise ValueError(f'unsupported semiotic class: {self.semiotic_class}')
        if not isinstance(self.id, str) or not re.fullmatch(
            rf'{self.semiotic_class}\.[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*', self.id
        ):
            raise ValueError(f'invalid rule id: {self.id!r}')
        if type(self.priority) is not int:
            raise ValueError(f'invalid priority: {self.id}')
        if not all(callable(fn) for fn in (self.pattern, self.parse, self.render)):
            raise TypeError(f'non-callable rule operation: {self.id}')
        if self.contextual_render is not None and not callable(self.contextual_render):
            raise TypeError('non-callable contextual renderer')


@dataclass(frozen=True)
class CompiledRule:
    spec: RuleSpec
    regex: re.Pattern[str]
