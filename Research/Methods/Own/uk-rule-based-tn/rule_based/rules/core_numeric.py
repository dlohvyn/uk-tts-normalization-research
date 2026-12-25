"""Core-only cardinal/decimal composition; shared morphology, original spans."""
import re
from ..context.suffix import literal_suffix
from functools import lru_cache
from ..rule_contracts import RuleSpec
from ..patterns import SIGN, optional, integer, decimal, number, alternatives, SPACE
from ..parsing.numeric import parse_number, MAX_CORE_FRACTION_DIGITS
from ..verbalization.cardinal import verbalize_cardinal
from ..verbalization.decimal import verbalize_decimal
from ..verbalization.quantity import cardinal_noun_features, verbalize_quantity
from ..verbalization.morphology import Case
from ..resources import ROOT, read_json
from .local_context import analyze_noun, right_word
from .quantity_common import (NOUNS, SCALES, S, O, L, R, parse_value, exact,
                              context_cases, RenderedQuantity, render)
from . import digit

CORE_DECIMAL_PLACES = MAX_CORE_FRACTION_DIGITS
CUES=read_json(ROOT/'numeric_context.json')

def cue(left, phrases):
    return literal_suffix(left, phrases)

def scale_expression(locale):
    # Ukrainian markers may be separated; unambiguous compact English markers
    # are recognized in English locales only. m/K/B/T remain guarded by legacy.
    uk=alternatives(k for k in SCALES if k in ('тис.','тис','млн','млрд','трлн'))
    en=alternatives(k for k in SCALES if k not in ('тис.','тис','млн','млрд','трлн'))
    return S+uk if locale.decimal==',' else rf'(?:{S}{uk}|{O}{en})'

@lru_cache(maxsize=3)
def patterns(locale):
    n=number(locale); sc=scale_expression(locale)
    # En dash is unambiguous enough for the baseline; bare hyphen can be math/date.
    dash=O+'–'+O
    return {'range':rf'{L}(?P<lower>{n}){dash}(?P<upper>{n})(?P<scale>{sc})?{R}',
            'scaled':rf'{L}(?P<value>{n})(?P<scale>{sc}){R}',
            'CARDINAL':optional(SIGN)+integer(locale),
            'DECIMAL':optional(SIGN)+decimal(locale)}

def parse_numeric(raw,locale,allow_padded=False):
    try:return parse_number(raw,locale,max_fraction_digits=CORE_DECIMAL_PLACES)
    except ValueError as exc:
        if allow_padded and str(exc)=='leading_zero_or_digit_sequence':
            return parse_value(raw,locale,max_fraction_digits=CORE_DECIMAL_PLACES)
        raise

def hypotheses(m, v):
    cases=context_cases(m)
    left=m.string[:m.start()]
    word=right_word(m)
    analyses=analyze_noun(word) if word else ()
    if not analyses:
        # With a following unknown word, keep alternative genders if the
        # numeral can depend on that word. Isolated values retain the default.
        # This conservative heuristic can abstain on non-noun neighbors.
        genders=('m','f','n') if word and v.fractional_digits is None and v.integer%10 in (1,2) and v.integer%100 not in (11,12) else ('m',)
        return {(c,g,a) for c in cases for g in genders for a in ((False,True) if word and c==Case.ACC else (False,))}
    out=set()
    # If no adjacent grammatical cue, first try direct forms, preserving the
    # previous nominative default on a bare counted phrase. Use oblique noun
    # evidence only if direct forms are incompatible.
    from .local_context import adjacent_cases
    _,found=adjacent_cases(m)
    explicit=found or bool(re.search(r'(?<!\w)(?:дорівнює|понад|за|протягом|упродовж)'+S+r'\Z',left,re.I))
    for c in (cases if explicit else set(Case)):
        for a in analyses:
            wanted=cardinal_noun_features(v.integer,c,animate=bool(a.animate)) if v.fractional_digits is None else ('singular',Case.GEN)
            if (a.number,a.case)==wanted:out.add((c,a.gender or 'm',bool(a.animate)))
    if not explicit:
        direct={h for h in out if h[0] in (Case.NOM,Case.ACC)}
        if direct:out=direct
    return out

def single(m,locale,cls):
    raw=m[0];left=m.string[:m.start()]
    v=parse_numeric(raw,locale,allow_padded=cue(left,CUES['quantity_left']) or bool(analyze_noun(right_word(m) or '')))
    if v.number_type!=cls:raise ValueError('numeric_class_mismatch')
    hs=hypotheses(m,v)
    forms={bare(v,c,g,a) for c,g,a in hs}
    if len(forms)!=1:raise ValueError('numeric_ambiguous_grammar')
    meta=v.attributes();meta['grammar_hypotheses']=[{'case':c.value,'gender':g,'animate':a} for c,g,a in sorted(hs,key=lambda h:(h[0].value,h[1],h[2]))]
    return RenderedQuantity(forms.pop(),meta)

def bare(v,c,g='m',a=False):
    if v.number_type=='CARDINAL':return verbalize_cardinal(v,case=c,gender=g,animate=a)
    return verbalize_decimal(v,case=c,max_fraction_digits=CORE_DECIMAL_PLACES)

def scaled(v,marker,c):
    noun=NOUNS[SCALES[marker][0]]
    # Reuse explicit number-noun agreement for cardinals; decimal precision is
    # opt-in here, without changing the legacy quantity API.
    if v.number_type=='CARDINAL':return verbalize_quantity(v,noun,case=c)
    return bare(v,c)+' '+noun.form('singular','genitive')

def compound(m,locale,cls,kind):
    if digit.has_digit_cue(m.string[:m.start()]):raise ValueError('numeric_digit_context')
    marker=(m['scale'] or '').strip() or None
    if marker in ('m','K','B','T'):raise ValueError('numeric_ambiguous_compact_scale')
    if kind=='scaled':
        v=parse_numeric(m['value'],locale)
        if v.number_type!=cls:raise ValueError('numeric_class_mismatch')
        forms={scaled(v,marker,c) for c in context_cases(m)}
        if len(forms)!=1:raise ValueError('numeric_ambiguous_grammar')
        return RenderedQuantity(forms.pop(),{**v.attributes(),'numeric_scale':marker,'exact_quantity':str(exact(v,marker))})
    a,b=(parse_numeric(m[k],locale) for k in ('lower','upper'))
    if ('DECIMAL' if 'DECIMAL' in (a.number_type,b.number_type) else 'CARDINAL')!=cls:raise ValueError('numeric_class_mismatch')
    if a.sign or b.sign or a.exact>b.exact:raise ValueError('numeric_unsupported_range')
    left=m.string[:m.start()]
    # With an adjacent known counted noun, resolve the agreement of both bounds
    # rather than injecting an incompatible preposition (e.g. з ... учасниками).
    analyses=analyze_noun(right_word(m) or '')
    if analyses and not marker:
        from .local_context import adjacent_cases
        _,found=adjacent_cases(m)
        ext=bool(re.search(r'(?<!\w)від'+S+r'\Z',left,re.I))
        gen_compatible=any((a.number,a.case)==(cardinal_noun_features(b.integer,Case.GEN,animate=bool(a.animate)) if b.number_type=='CARDINAL' else ('singular',Case.GEN)) for a in analyses)
        if ext and not gen_compatible:raise ValueError('numeric_range_noun_conflict')
        if not ext and (found or not gen_compatible):
            hs=hypotheses(m,b)
            forms={bare(a,c,g,an)+' — '+bare(b,c,g,an) for c,g,an in hs}
            if len(forms)!=1:raise ValueError('numeric_ambiguous_range_grammar')
            result=forms.pop()
        else:result=None
    else:result=None
    if result is None:
        ext=bool(re.search(r'(?<!\w)від'+S+r'\Z',left,re.I))
        if not ext and context_cases(m)!={Case.NOM}:raise ValueError('numeric_range_context_unresolved')
        g=NOUNS[SCALES[marker][0]].gender if marker else 'm'
        result=('' if ext else 'від ')+bare(a,Case.GEN,g)+' до '+(scaled(b,marker,Case.GEN) if marker else bare(b,Case.GEN))
    return RenderedQuantity(result,{'number_type':cls,'quantity_type':'RANGE','numeric_scale':marker,'lower':{**a.attributes(),'exact_quantity':str(exact(a,marker))},'upper':{**b.attributes(),'exact_quantity':str(exact(b,marker))}})

def rule(cls,kind,priority):
    def pattern(locale,units):return patterns(locale)[cls if kind=='single' else kind]
    def parse(m,locale,units):return single(m,locale,cls) if kind=='single' else compound(m,locale,cls,kind)
    return RuleSpec(cls+'.'+({'CARDINAL':'basic','DECIMAL':'explicit_precision'}[cls] if kind=='single' else kind),cls,priority,pattern,parse,render)

# Mixed ranges belong to DECIMAL. Filter shape before ranking to avoid
# incorrect same-span claims by the higher-priority decimal rule.
def numeric_guard(ctx,spec):
    if spec.semiotic_class not in ('CARDINAL','DECIMAL'):return None
    kind=spec.id.split('.')[1]
    if kind not in ('range','scaled'):return None
    from ..locales import LOCALES
    loc=LOCALES[ctx.locale_id];m=re.fullmatch(patterns(loc)[kind],ctx.original)
    if m is None:return 'numeric_shape_mismatch'
    values=[m[k] for k in ('lower','upper')] if kind=='range' else [m['value']]
    cls='DECIMAL' if any(loc.decimal in v for v in values) else 'CARDINAL'
    return None if cls==spec.semiotic_class else 'numeric_class_mismatch'

RULES=tuple(rule(cls,k,p) for cls,base in (('CARDINAL',100),('DECIMAL',200)) for k,p in (('single',base),('scaled',290),('range',330)))

def spans(text,locale):
    for kind in ('range','scaled'):
        for m in re.finditer(patterns(locale)[kind],text):yield m.span()
