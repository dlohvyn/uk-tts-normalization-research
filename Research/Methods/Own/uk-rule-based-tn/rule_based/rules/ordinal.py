"""Explicit ordinal suffixes, scale compounds and narrow page/Roman contexts."""
from dataclasses import dataclass
import re
from ..rule_contracts import RuleSpec
from ..patterns import integer, SIGN, optional, SPACE, alternatives
from ..parsing.numeric import parse_number
from ..verbalization.ordinal import ordinal, MAX_CARDINAL
from ..verbalization.morphology import Case, agreement
from ..verbalization.adjective import AdjectiveGrammar
from .local_context import adjacent_cases, right_word, isolated, analyze_noun

# A bounded inventory, not an assertion of exhaustive normative suffixes.
_SUFFIXES = ('й','ий','ій','ша','га','тя','та','ма','а','ше','ге','тє','те','ме','е','є',
             'го','ого','ього','му','ому','ьому','ї','ої','ьої','у','ю','ту','шу','гу',
             'ою','ьою','им','ім','м','і','ті','ші','гі','мі','х','их','іх','ими','іми','ми')
_SCALES={'тисячн':1000,'мільйонн':10**6,'мільярдн':10**9,'трильйонн':10**12}
_SCALE_ENDINGS=('ий','а','е','ого','ому','ої','ій','у','ою','им','і','их','ими','ім')
_ROMAN_VALUE={'I':1,'V':5,'X':10,'L':50,'C':100,'D':500,'M':1000}
_ROMAN_CANONICAL=re.compile(r'M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})')
_PAGE_FORMS=('сторінка','сторінці','сторінку','сторінкою')
_ROMAN_FORMS=('розділ','розділу','розділом','розділі','том','тому','томом','томі')

def pattern(locale, units):
    scaled=alternatives(s+e for s in _SCALES for e in _SCALE_ENDINGS)
    suffix=alternatives(_SUFFIXES)
    # Broad suffix discovery for all locales; Ukrainian/English distinction in parser.
    return rf'{optional(SIGN)}(?P<value>{integer(locale)})(?:-(?P<ua>{scaled}|{suffix})|(?P<en>st|nd|rd|th))'

def roman_pattern(locale,units):
    return rf'(?P<roman>[IVXLCDM]+)(?={SPACE}+{alternatives(_ROMAN_FORMS)}(?!\w))'

def page_pattern(locale,units):
    return rf'(?P<value>{integer(locale)})(?={SPACE}+{alternatives(_PAGE_FORMS)}(?!\w))'

@dataclass(frozen=True)
class OrdinalValue:
    value:int
    original:str
    notation:str
    suffix:str|None
    replacement:str
    hypotheses:tuple[AdjectiveGrammar,...]
    def attributes(self):
        return {'number_type':'ORDINAL','value':str(self.value),'original_numeric':self.original,
                'notation':self.notation,'suffix':self.suffix,
                'grammar_hypotheses':[{'case':h.case.value,'gender':h.gender,'number':h.number,'animate':h.animate} for h in self.hypotheses]}


def _resolve(match,n,suffix,notation):
    cases,has_cue=adjacent_cases(match)
    word=right_word(match); analyses=analyze_noun(word) if word else ()
    if not cases: raise ValueError('ordinal_conflicting_government')
    if analyses:
        hs={AdjectiveGrammar(a.case,a.gender if a.number=='singular' else None,a.number,a.animate)
            for a in analyses if a.case in cases}
    else:
        hs={AdjectiveGrammar(c,g,num,a) for c in cases for num in ('singular','plural')
            for g in (('m','f','n') if num=='singular' else (None,)) for a in (False,True)}
    outputs={}
    for h in sorted(hs,key=lambda h:(h.case.value,h.number,h.gender or '',str(h.animate))):
        out=ordinal(n,h.gender,case=h.case,number=h.number,animate=h.animate)
        # Match the actual last component. '-й' is not proof of masculine gender.
        if suffix and notation in ('uk_suffix','scaled') and not out.split()[-1].endswith(suffix): continue
        outputs.setdefault(out,[]).append(h)
    if not outputs: raise ValueError('ordinal_suffix_context_conflict')
    if len(outputs)>1 and isolated(match) and not has_cue:
        direct=ordinal(n)
        if direct in outputs: outputs={direct:outputs[direct]}
    if len(outputs)!=1: raise ValueError('ordinal_ambiguous_grammar')
    replacement,hypotheses=next(iter(outputs.items()))
    return OrdinalValue(n,match[0],notation,suffix,replacement,tuple(hypotheses))


def parse(match,locale,units):
    n=parse_number(match['value'],locale).integer
    if match[0][0] in '+-−' or n==0: raise ValueError('ordinal_signed_or_zero_out_of_scope')
    if match['en']:
        if locale.decimal!='.': raise ValueError('ordinal_english_suffix_locale_mismatch')
        expected='th' if 11<=n%100<=13 else {1:'st',2:'nd',3:'rd'}.get(n%10,'th')
        if match['en']!=expected: raise ValueError('ordinal_invalid_english_suffix')
        return _resolve(match,n,match['en'],'english_suffix')
    suffix=match['ua']
    if locale.decimal!=',': raise ValueError('ordinal_ukrainian_suffix_locale_mismatch')
    for stem,multiplier in _SCALES.items():
        if suffix.startswith(stem):
            if not 1<=n<=999 or n*multiplier>MAX_CARDINAL: raise ValueError('ordinal_scale_coefficient_out_of_scope')
            return _resolve(match,n*multiplier,suffix,'scaled')
    return _resolve(match,n,suffix,'uk_suffix')


def parse_roman(match,locale,units):
    raw=match['roman']
    if not _ROMAN_CANONICAL.fullmatch(raw): raise ValueError('ordinal_invalid_roman')
    values=[_ROMAN_VALUE[c] for c in raw]
    n=sum(-v if i+1<len(values) and v<values[i+1] else v for i,v in enumerate(values))
    return _resolve(match,n,None,'roman')


def parse_page(match,locale,units):
    n=parse_number(match['value'],locale).integer
    if n==0 or agreement(n)=='one': raise ValueError('ordinal_page_cardinal_ambiguity')
    return _resolve(match,n,None,'bare_page')


def render(value): return value.replacement

RULE=RuleSpec('ORDINAL.explicit_suffix','ORDINAL',350,pattern,parse,render)
ROMAN_RULE=RuleSpec('ORDINAL.roman_context','ORDINAL',350,roman_pattern,parse_roman,render)
PAGE_RULE=RuleSpec('ORDINAL.bare_page','ORDINAL',350,page_pattern,parse_page,render)
