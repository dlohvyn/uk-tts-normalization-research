"""Explicit adjective agreement for ordinal hard/soft consonant stems.

Not a general Ukrainian adjective analyser. Vocative is the attributive
nominative form; standalone address constructions are outside the contract.
"""
from dataclasses import dataclass
from enum import Enum


class AdjectiveCase(str, Enum):
    NOM = 'nominative'
    GEN = 'genitive'
    DAT = 'dative'
    ACC = 'accusative'
    INS = 'instrumental'
    LOC = 'locative'
    VOC = 'vocative'


@dataclass(frozen=True)
class AdjectiveGrammar:
    case: AdjectiveCase | str = AdjectiveCase.NOM
    gender: str | None = 'm'
    number: str = 'singular'
    animate: bool | None = None
    short_locative: bool = False

    def __post_init__(self):
        try:
            object.__setattr__(self, 'case', AdjectiveCase(self.case))
        except (TypeError, ValueError) as exc:
            raise ValueError('unknown_or_unsupported_case') from exc
        if self.number not in ('singular', 'plural'):
            raise ValueError('unknown_or_unsupported_number')
        if self.gender not in ('m', 'f', 'n', None):
            raise ValueError('unknown_or_unsupported_gender')
        if self.number == 'singular' and self.gender is None:
            raise ValueError('unresolved_gender')
        if self.animate is not None and type(self.animate) is not bool:
            raise ValueError('invalid_animacy')
        if type(self.short_locative) is not bool or (self.short_locative and
                (self.case != AdjectiveCase.LOC or self.number != 'singular' or self.gender not in ('m','n'))):
            raise ValueError('invalid_locative_variant')


# Columns: nominative, genitive, dative, accusative (inanimate), instrumental, locative.
# The soft paradigm applies to consonant stems such as трет-, not й-stems.
_ENDINGS = {
    'hard': {
        'm': ('ий','ого','ому','ий','им','ому'),
        'f': ('а','ої','ій','у','ою','ій'),
        'n': ('е','ого','ому','е','им','ому'),
        'pl': ('і','их','им','і','ими','их'),
    },
    'soft': {
        'm': ('ій','ього','ьому','ій','ім','ьому'),
        'f': ('я','ьої','ій','ю','ьою','ій'),
        'n': ('є','ього','ьому','є','ім','ьому'),
        'pl': ('і','іх','ім','і','іми','іх'),
    },
}
_COLUMNS = (AdjectiveCase.NOM, AdjectiveCase.GEN, AdjectiveCase.DAT,
            AdjectiveCase.ACC, AdjectiveCase.INS, AdjectiveCase.LOC)


def inflect_adjective(stem: str, group: str, grammar: AdjectiveGrammar) -> str:
    """Realize a validated hard/soft stem with explicit grammatical features."""
    if not isinstance(stem, str) or not stem or not stem.isalpha() and not stem.replace('’','').isalpha():
        raise ValueError('invalid_adjective_stem')
    if group not in _ENDINGS:
        raise ValueError('unsupported_adjective_group')
    if not isinstance(grammar, AdjectiveGrammar):
        raise TypeError('expected_AdjectiveGrammar')
    slot = 'pl' if grammar.number == 'plural' else grammar.gender
    case = AdjectiveCase.NOM if grammar.case == AdjectiveCase.VOC else grammar.case
    if case == AdjectiveCase.ACC and slot in ('m','pl'):
        if grammar.animate is None:
            raise ValueError('unresolved_animacy')
        if grammar.animate:
            case = AdjectiveCase.GEN
    if grammar.short_locative:
        return stem + 'ім'
    return stem + _ENDINGS[group][slot][_COLUMNS.index(case)]
