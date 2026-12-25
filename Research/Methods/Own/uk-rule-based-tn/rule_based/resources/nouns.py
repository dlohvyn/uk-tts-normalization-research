"""Shared immutable noun paradigms, independent of semiotic class."""
from dataclasses import dataclass
from collections.abc import Mapping
from types import MappingProxyType

CASES = ('nominative', 'genitive', 'dative', 'accusative', 'instrumental', 'locative')
DIRECT = ('one', 'few', 'many', 'decimal')


def word(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


@dataclass(frozen=True)
class NounLexeme:
    id: str
    gender: str
    forms: Mapping[str, str]
    paradigm: Mapping[str, Mapping[str, str]] | None = None
    animate: bool = False

    def form(self, number, case):
        if number not in ('singular', 'plural') or case not in CASES:
            raise ValueError('invalid_noun_features')
        if self.paradigm is not None:
            return self.paradigm[number][case]
        # Backwards-compatible entries contain four direct-reading forms only.
        known = {('singular','nominative'):'one', ('plural','nominative'):'few',
                 ('plural','genitive'):'many', ('singular','genitive'):'decimal'}
        if (number, case) not in known:
            raise ValueError('missing_noun_paradigm')
        return self.forms[known[number,case]]


def make_noun(key, entry):
    if not word(key) or not isinstance(entry, dict) or entry.get('gender') not in ('m','f','n'):
        raise ValueError(f'invalid noun: {key}')
    animate = entry.get('animate', False)
    if type(animate) is not bool:
        raise ValueError(f'invalid animacy: {key}')
    p = entry.get('paradigm')
    forms = {field: entry[field] for field in DIRECT if field in entry}
    if forms and (set(forms) != set(DIRECT) or not all(word(x) for x in forms.values())):
        raise ValueError(f'bad form: {key}')
    if p is not None:
        if not isinstance(p,dict) or set(p) != {'singular','plural'}:
            raise ValueError(f'invalid noun paradigm: {key}')
        if any(not isinstance(row,dict) or set(row) != set(CASES) or not all(word(v) for v in row.values()) for row in p.values()):
            raise ValueError(f'invalid noun paradigm: {key}')
        derived = {'one':p['singular']['nominative'], 'few':p['plural']['nominative'],
                   'many':p['plural']['genitive'], 'decimal':p['singular']['genitive']}
        if forms and forms != derived:
            raise ValueError(f'inconsistent noun forms: {key}')
        forms = derived
        p = MappingProxyType({n:MappingProxyType(dict(row)) for n,row in p.items()})
    if not forms:
        raise ValueError(f'missing noun forms: {key}')
    return NounLexeme(key,entry['gender'],MappingProxyType(forms),p,animate)
