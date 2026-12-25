"""Simple FRACTION rule; contextual vetoes and conservative reading policy."""
from dataclasses import dataclass
import re
from ..rule_contracts import RuleSpec
from ..fraction_patterns import simple_fraction_pattern
from ..parsing.fraction import parse_fraction, FractionValue
from ..verbalization.fraction import verbalize_fraction
from ..verbalization.morphology import Case
from ..patterns import SPACE, alternatives
from ..resources import ROOT, read_json
from .local_context import adjacent_cases, isolated, right_word

_CUES=read_json(ROOT/'fraction_context.json')

@dataclass(frozen=True)
class ContextualFraction:
    value:FractionValue
    replacement:str
    cases:tuple[Case,...]
    evidence:str
    def attributes(self):
        return {**self.value.attributes(),'grammar_cases':[c.value for c in self.cases],
                'reading_mode':'FRACTIONAL','structure_policy':'PRESERVE_STRUCTURE','context_evidence':self.evidence}


def pattern(locale,units): return simple_fraction_pattern()


def _left(match,phrases):
    return bool(re.search(r'(?<![\w-])'+alternatives(phrases)+SPACE+rf'*(?:[:—–-]{SPACE}*)?\Z',match.string[:match.start()],re.I))


def parse(match,locale,units):
    v=parse_fraction(match[0],locale)
    # Context vetoes precede any direct reading, including Unicode forms.
    word=right_word(match)
    if _left(match,_CUES['nonfraction_left']): raise ValueError('fraction_nonfraction_context')
    lexical=_left(match,_CUES['fraction_left']) or bool(word and word.casefold() in _CUES['fraction_right'])
    unmistakable=v.notation!='ordinary' or v.fraction_separator=='⁄' or v.integer_part is not None or bool(v.sign)
    if lexical: evidence='fraction_lexical_context'
    elif unmistakable: evidence='fraction_explicit_notation'
    else:
        # Plain slash notation is ambiguous. Admit only isolated cases outside
        # plausible day/month and year-like identifier shapes; no universal claim.
        date_like=(1<=v.numerator<=31 and 1<=v.denominator<=12) or (1<=v.numerator<=12 and 1<=v.denominator<=31)
        year_like=v.denominator>=1000 or v.numerator>=1000
        if date_like or year_like or not isolated(match): raise ValueError('fraction_ambiguous_slash_context')
        evidence='isolated_noncalendar_shape'
    cases,has_cue=adjacent_cases(match)
    if not has_cue: cases={Case.NOM}
    outputs={}
    for case in sorted(cases,key=lambda c:c.value):
        out=verbalize_fraction(v,case=case)
        outputs.setdefault(out,[]).append(case)
    if len(outputs)!=1: raise ValueError('fraction_ambiguous_grammar')
    out,cs=next(iter(outputs.items()))
    return ContextualFraction(v,out,tuple(cs),evidence)


def render(value): return value.replacement

RULE=RuleSpec('FRACTION.simple','FRACTION',340,pattern,parse,render)
