"""Explicit grammatical features; no contextual inference in this module."""
from dataclasses import dataclass
from enum import Enum


class Case(str, Enum):
    NOM = 'nominative'
    GEN = 'genitive'
    DAT = 'dative'
    ACC = 'accusative'
    INS = 'instrumental'
    LOC = 'locative'


@dataclass(frozen=True)
class Grammar:
    case: Case | str = Case.NOM
    gender: str | None = 'm'
    animate: bool | None = None

    def __post_init__(self):
        try:
            object.__setattr__(self, 'case', Case(self.case))
        except (ValueError, TypeError) as exc:
            raise ValueError('unknown_or_unsupported_case') from exc
        if self.gender not in ('m', 'f', 'n', None):
            raise ValueError('unknown_or_unsupported_gender')
        if self.animate is not None and type(self.animate) is not bool:
            raise ValueError('invalid_animacy')


def agreement(n: int) -> str:
    """Direct cardinal quantity class, not a general noun inflector."""
    if 11 <= n % 100 <= 14:
        return 'many'
    if n % 10 == 1:
        return 'one'
    if n % 10 in (2, 3, 4):
        return 'few'
    return 'many'
