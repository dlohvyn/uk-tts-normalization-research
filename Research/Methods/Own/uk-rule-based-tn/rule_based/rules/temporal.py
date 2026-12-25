"""Local temporal rules using shared lexical and numeric infrastructure."""
import re
from ..context.suffix import literal_suffix
from functools import lru_cache
from ..patterns import SPACE, alternatives, number
from ..fraction_patterns import simple_fraction_pattern
from ..parsing.temporal import REGISTRY, ALIASES, PERIODS, TimeValue, DurationValue, TemporalRange, positional_duration
from ..parsing.numeric import parse_number
from ..parsing.fraction import parse_fraction
from ..verbalization.temporal import verbalize_temporal
from ..verbalization.morphology import Case
from ..rule_contracts import RuleSpec
from ..locales import LOCALES
from ..context.guards import ProtectedRegion
from .local_context import adjacent_cases

S=SPACE+'+'; O=SPACE+'*'; L=r'(?<![\w./:+−-])'; R=r'(?!\w|[./:][0-9]|[/·⋅^])'
SEP=O+r'[-–—]'+O
P='(?i:'+alternatives(PERIODS)+r')'
_SYMBOLS={'h','s','ms','min','d','с','мс'}
def unit_pattern(keys):
    aliases=[a for a,k in ALIASES.items() if k in keys]
    # Match SI-style symbols case-sensitively, lexical aliases case-insensitively.
    return '(?:'+'|'.join(re.escape(a) if a in _SYMBOLS else '(?i:'+re.escape(a)+')' for a in sorted(aliases,key=lambda a:(-len(a),a)))+')'
U=unit_pattern(set(ALIASES.values()))
H=unit_pattern({'hour'})
M=unit_pattern({'minute'})
SEC=unit_pattern({'second'})
COLON=r'[0-9]+:[0-9]+(?::[0-9]+)?'
CLOCK=rf'(?:{COLON}(?:{O}{P})?|[0-9]{{1,2}}{S}{P})'
CLOCK_UNITS=rf'[0-9]{{1,2}}{O}{H}(?:{S}[0-9]{{1,2}}{O}{M}(?:{S}[0-9]{{1,2}}{O}{SEC})?)?(?:{S}{P})?'
ORD_HOUR=rf'[0-9]{{1,2}}-(?:та|ша|га|тя|а|у|ту|шу|гу|тю|ої|тої|шої|гої|ій|тій|шій|гій){S}{H}'

def cue(left,key):return literal_suffix(left, REGISTRY[key])
def fmt(left):
    if cue(left,'hm_left'):return 'HM'
    if cue(left,'ms_left'):return 'MS'
    return None

def context_case(m,clock=False):
    left=m.string[:m.start()]
    if clock and literal_suffix(left,('о', 'об'),boundary=r'(?<!\w)',required_space=True,separator=False):return Case.LOC
    if literal_suffix(left,('протягом', 'упродовж'),boundary=r'(?<!\w)',required_space=True,separator=False):return Case.GEN
    if literal_suffix(left,('за',),boundary=r'(?<!\w)',required_space=True,separator=False):return Case.ACC
    cases,found=adjacent_cases(m)
    if not found:return Case.NOM
    if clock and cases=={Case.ACC,Case.LOC}:return Case.ACC if literal_suffix(left,('на',),boundary=r'(?<!\w)',required_space=True,separator=False) else Case.LOC
    if len(cases)!=1:raise ValueError('temporal_ambiguous_grammar')
    return next(iter(cases))

def _clock(raw,case,period_override=None):
    original=raw
    pm=re.search(O+rf'(?P<p>{P})\Z',raw); period=period_override
    if pm:period=PERIODS[pm['p'].casefold()]; raw=raw[:pm.start()].rstrip(' \u00a0\u202f')
    if ':' in raw: nums=raw.split(':')
    elif re.fullmatch(r'[0-9]{1,2}',raw):nums=[raw]
    elif re.fullmatch(ORD_HOUR,raw,re.I):
        mm=re.match(r'([0-9]+)-([^\s]+)',raw); nums=[mm[1]]
        from ..verbalization.ordinal import ordinal
        if not ordinal(int(nums[0]),'f',case=case).endswith(mm[2]):raise ValueError('clock_ordinal_suffix_conflict')
    else:nums=re.findall(r'[0-9]+',raw)
    if len(nums)>3 or not nums or len(nums[0])>2 or any(len(n)!=2 for n in nums[1:]) and ':' in raw:raise ValueError('invalid_clock_format')
    return TimeValue(original,*((nums+[None]*3)[:3]),day_period=period,case=case)

@lru_cache(maxsize=3)
def patterns(loc):
    locale=LOCALES[loc]; n=rf'(?:{simple_fraction_pattern()}|{number(locale)})'; q=rf'{n}{O}{U}'
    return {'time_range':rf'{L}(?:{CLOCK}{SEP}{CLOCK}|[0-9]{{1,2}}{SEP}[0-9]{{1,2}}{S}{P}){R}',
            'duration_range':rf'{L}(?:{q}{SEP}{q}|{n}{SEP}{q}|{COLON}{SEP}{COLON}){R}',
            'clock':rf'{L}{CLOCK}{R}', 'clock_units':rf'{L}(?:{ORD_HOUR}|{CLOCK_UNITS}){R}',
            'duration_positional':rf'{L}{COLON}{R}', 'duration_units':rf'{L}{q}(?:{S}{q})*{R}'}

def _components(raw,loc):
    n=rf'(?:{simple_fraction_pattern()}|{number(LOCALES[loc])})'; q=re.compile(rf'(?P<n>{n}){O}(?P<u>{U})(?!\w)'); out=[]; end=0
    for m in q.finditer(raw):
        if raw[end:m.start()].strip():raise ValueError('invalid_duration_units')
        r=m['n']; k=ALIASES[m['u'].casefold()]
        v=parse_fraction(r,LOCALES[loc]) if re.fullmatch(simple_fraction_pattern(),r) else parse_number(r,LOCALES[loc]);out.append((v,k));end=m.end()
    if end!=len(raw) or not out:raise ValueError('invalid_duration_units')
    return tuple(out)

def _loc(locale):return next(k for k,v in LOCALES.items() if v is locale)

def _pos_format(raw,left):
    if raw.count(':')==2:return 'HMS'
    f=fmt(left)
    if f:return f
    raise ValueError('duration_hm_ms_ambiguous')

def _clock_allowed(raw,left,kind):
    explicit=bool(re.search(P+r'\Z',raw)) or bool(re.fullmatch(ORD_HOUR,raw,re.I))
    if cue(left,'duration_left') or fmt(left):return False
    if explicit:return True
    if kind=='clock_units':return cue(left,'clock_left')
    # Bare colon notation: conventional clock for two-digit hours or >12;
    # nonpadded 1–12 is conservatively ambiguous without a clock cue.
    return cue(left,'clock_left') or bool(re.match(r'[0-9]{2}:',raw)) or bool(re.search(r'(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[./][0-9]{1,2}[./][0-9]{4})'+S+r'\Z',left))

def _allowed(kind,raw,left):
    if kind.startswith('clock') or kind=='time_range': return _clock_allowed(raw,left,'clock_units' if kind=='clock_units' else 'clock')
    if kind=='duration_positional' or kind=='duration_range' and ':' in raw:
        return bool(fmt(left) or cue(left,'duration_left'))
    if kind.startswith('duration'):
        if re.fullmatch(r'[0-9]{4}'+S+r'(?:р\.|рік|року|році|роком)',raw,re.I) and not cue(left,'duration_left'):return False
        if cue(left,'clock_left') and re.fullmatch(CLOCK_UNITS,raw,re.I):return False
    return True

def temporal_guard(ctx,rule):
    if rule.semiotic_class not in ('TIME','DURATION'):return None
    kind=rule.id.split('.')[1]
    if not _allowed(kind,ctx.original,ctx.left):return 'temporal_context_required'
    return None

def _parse(kind,m,locale):
    raw=m[0];left=m.string[:m.start()];loc=_loc(locale);clock=kind in ('clock','clock_units','time_range')
    if not _allowed(kind,raw,left):raise ValueError('temporal_context_required')
    if kind.endswith('range'):
        if literal_suffix(left,('до', 'після', 'на', 'протягом'),boundary=r'(?<!\w)',required_space=True,separator=False):raise ValueError('temporal_range_context_unresolved')
        # Negative signs are outside this core; split only the range separator.
        parts=re.split(SEP,raw,maxsplit=1)
        if len(parts)!=2:raise ValueError('invalid_temporal_range')
        a,b=parts; ext=bool(literal_suffix(left,('від', 'з', 'із', 'зі'),boundary=r'(?<!\w)',required_space=True,separator=False))
        if clock:
            y=_clock(b,Case.GEN);shared=y.day_period is not None and not re.search(P+r'\Z',a);x=_clock(a,Case.GEN,y.day_period if shared else None)
            if x.day_period is None and y.day_period is not None or x.day_period is not None and y.day_period is None:raise ValueError('range_period_ambiguous')
            return TemporalRange(raw,x,y,ext,shared_period=shared)
        if ':' in raw:
            f=_pos_format(a,left);x=positional_duration(a,f);y=positional_duration(b,f);shared=False
        else:
            y=DurationValue(b,_components(b,loc));shared=bool(re.fullmatch(rf'(?:{simple_fraction_pattern()}|{number(locale)})',a))
            if shared:
                if len(y.components)!=1:raise ValueError('duration_range_unit_ambiguous')
                v=parse_fraction(a,locale) if re.fullmatch(simple_fraction_pattern(),a) else parse_number(a,locale)
                x=DurationValue(a,((v,y.components[0][1]),))
            else:x=DurationValue(a,_components(a,loc))
            if len(x.components)!=1 or len(y.components)!=1 or x.components[0][1]!=y.components[0][1]:raise ValueError('duration_range_incompatible_units')
        if x.total_seconds is not None and y.total_seconds is not None and x.total_seconds>y.total_seconds:raise ValueError('duration_range_reversed')
        if len(x.components)==len(y.components)==1 and x.components[0][0].exact>y.components[0][0].exact:raise ValueError('duration_range_reversed')
        return TemporalRange(raw,x,y,ext,shared_unit=shared)
    c=context_case(m,clock)
    if clock:return _clock(raw,c)
    if kind=='duration_positional':return positional_duration(raw,_pos_format(raw,left),c)
    return DurationValue(raw,_components(raw,loc),case=c)

def _rule(kind):
    cls='TIME' if kind.startswith('clock') or kind=='time_range' else 'DURATION'
    def pattern(locale,units):return patterns(_loc(locale))[kind]
    def parse(m,locale,units):return _parse(kind,m,locale)
    return RuleSpec(cls+'.'+kind,cls,445 if kind.endswith('range') else 420 if cls=='TIME' else 415,pattern,parse,verbalize_temporal)
RULES=tuple(_rule(k) for k in patterns('uk-UA'))

def temporal_spans(text,loc):
    for kind,pat in patterns(loc).items():
        for m in re.finditer(pat,text):
            if kind.endswith('range') or _allowed(kind,m[0],text[:m.start()]):yield m.span()

# Extended shapes must be protected whole, not interpreted as ordinary clock subspans.
EXT=re.compile(r'(?<!\w)(?:[0-9]+:[0-9]+(?::[0-9]+)?(?:[.,][0-9]+(?:[ \u00a0\u202f]*(?:AM|PM|a\.m\.|p\.m\.|дп|пп))?|[ \u00a0\u202f]*(?:UTC|GMT|Z)(?:[+-][0-9]{2}:[0-9]{2})?|[+-][0-9]{2}:[0-9]{2})|P(?=[0-9T])(?:[0-9]+[YMWD])*(?:T(?:[0-9]+[HMS])+)?)(?!\w)',re.I)
UPPER_SYMBOL=re.compile(r'(?<!\w)[0-9]+[ \u00a0\u202f]*(?:S|MS|H|С|МС)(?!\w)')
def deferred_regions(text,loc):
    return tuple(ProtectedRegion(m.start(),m.end(),reason) for pat,reason in ((EXT,'deferred_temporal_extension'),(UPPER_SYMBOL,'unsupported_case_sensitive_unit')) for m in pat.finditer(text))
