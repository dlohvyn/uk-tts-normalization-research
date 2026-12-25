"""DATE rule-local recognition, context and validation. Output always Ukrainian."""
import re
from ..context.suffix import literal_suffix
from ..patterns import SPACE, alternatives
from ..parsing.date import DateValue, REGISTRY, MONTHS, MONTH_ALIASES, WEEKDAY_ALIASES, validate_date
from ..verbalization.date import verbalize_date
from ..verbalization.morphology import Case
from ..rule_contracts import RuleSpec
from .ordinal import _ROMAN_CANONICAL, _ROMAN_VALUE
from .local_context import adjacent_cases

S=SPACE+'+'
O=SPACE+'*'
D=r'[0-9]{1,2}'
Y=r'(?:[0-9]{4}|[0-9]{2})'
Y4=r'[0-9]{4}'
MONTH='(?i:'+alternatives(MONTH_ALIASES)+r')(?!\w)'
WEEK='(?i:'+alternatives(WEEKDAY_ALIASES)+r')(?!\w)'
WP=rf'(?:(?P<weekday>{WEEK}),?{S})?'
YEAR_MARK=r'(?i:роком|рокові|року|році|рік|р\.)(?!\w)'
YM=rf'(?:{S}(?P<year_marker>{YEAR_MARK}))?'
DAY_SUFFIX=r'(?P<suffix>st|nd|rd|th|-те|-тє|-ше|-ге|-ме|-е|-є|-го|-ого|-ього)?'
# Avoid recognizing a day prefix inside a longer numeric expression.
L=r'(?<![\w./:])'
R=r'(?!\w|[./:][0-9])'
PATS={
 'iso':rf'{L}{WP}(?P<year>{Y4})-(?P<month>[0-9]{{2}})-(?P<day>[0-9]{{2}}){YM}{R}',
 'numeric':rf'{L}{WP}(?P<a>{D})(?P<sep>[./])(?P<b>{D})(?P=sep)(?P<year>{Y}){YM}{R}',
 'day_month':rf'{L}{WP}(?P<a>{D})(?P<sep>[./])(?P<b>{D}){R}',
 'month_year':rf'{L}(?P<month>{D})\.(?P<year>{Y4}){YM}{R}',
 'named_dmy':rf'{L}{WP}(?P<day>{D}){DAY_SUFFIX}{S}(?P<month>{MONTH})(?:{S}(?P<year>{Y}){YM})?{R}',
 'named_mdy':rf'{L}{WP}(?P<month>{MONTH}){S}(?P<day>{D}){DAY_SUFFIX}(?:(?:,{O}|{S})(?P<year>{Y}){YM})?{R}',
 'named_my':rf'{L}(?P<month>{MONTH}){S}(?P<year>{Y4}){YM}{R}',
 'year':rf'{L}(?P<year>{Y4})(?P<suffix>-й|-го|-му)?{S}(?P<year_marker>{YEAR_MARK}){R}',
 'bare_year':rf'{L}(?P<year>{Y4}){R}(?={O}(?:[.!?…;,]|$))',
 'academic':rf'{L}(?P<year>{Y4})/(?P<end_year>{Y}){S}(?i:навчальний рік|н\.{O}р\.){R}',
 'period':rf'{L}(?P<roman>[IVXLCDM]+){S}(?P<period_marker>(?i:століття|столітті|століттям|століттю|ст\.|тисячоліття|тисячолітті|тисячоліттям|тисячоліттю|century|millennium)){R}',
 'decade':rf'{L}(?P<decade>(?:[0-9]{{4}}|[0-9]{{2}}))-(?P<suffix>ті|х|их){S}(?P<decade_marker>роки|роках|років){R}',
 'shared_range':rf'{L}(?P<day>{D}){O}[-–—]{O}(?P<end_day>{D}){S}(?P<month>{MONTH})(?:{S}(?P<year>{Y}){YM})?{R}',
}
COMPILED={k:re.compile(v) for k,v in PATS.items()}

def _cue(left, name):
    return literal_suffix(left, REGISTRY[name])

def _case_for_day(left):
    if _cue(left,'genitive_left'): return Case.GEN
    if _cue(left,'accusative_left'): return Case.ACC
    return Case.NOM

def _case_for_year(marker,left):
    marker=marker.casefold()
    if marker=='році': return Case.LOC
    if marker=='роком': return Case.INS
    if marker=='рокові': return Case.DAT
    if marker=='року': return Case.GEN
    if _cue(left,'genitive_left'): return Case.GEN
    if marker=='р.' and re.search(r'(?<!\w)(?:у|в)'+S+r'\Z',left,re.I): return Case.LOC
    return Case.NOM

def _locale_id(locale):
    from ..locales import LOCALES
    return next(k for k,v in LOCALES.items() if v is locale)

def _context_allowed(kind, raw, left, locale_id):
    if kind in ('day_month','month_year') and _cue(left,'numeric_left'): return False
    if kind=='day_month': return _cue(left,'calendar_left') or bool(re.match(r'(?i:'+alternatives(WEEKDAY_ALIASES)+r')',raw))
    if kind=='month_year': return locale_id=='uk-UA' or _cue(left,'calendar_left')
    if kind=='year': return not _cue(left,'duration_left')
    if kind=='bare_year': return bool(re.search(r'(?<!\w)(?:у|в)'+S+r'\Z',left,re.I)) or _cue(left,'year_left')
    return True

def date_guard(context,rule):
    if rule.semiotic_class!='DATE': return None
    kind=rule.id.split('.')[1]
    if not _context_allowed(kind,context.original,context.left,context.locale_id): return 'date_context_required'
    # Explicit non-calendar contexts must not silently become a date.
    if _cue(context.left,'numeric_left') and kind not in ('year','period','decade'): return 'date_noncalendar_context'
    return None

def _parse(kind,match,locale,units):
    g=match.groupdict(); raw=match[0]; left=match.string[:match.start()]; loc=_locale_id(locale)
    if not _context_allowed(kind,raw,left,loc): raise ValueError('date_context_required')
    year_raw=g.get('year'); year=int(year_raw) if year_raw and len(year_raw)==4 else None
    if year_raw=='00': raise ValueError('date_short_year_zero_unresolved')
    if kind=='academic':
        er=g['end_year']; ey=int(er) if len(er)==4 else year+1 if (year+1)%100==int(er) else None
        if year is None or ey!=year+1 or not 1<=year<9999: raise ValueError('date_invalid_academic_year')
        if _case_for_day(left)!=Case.NOM: raise ValueError('date_academic_oblique_unimplemented')
        return DateValue(raw,'ACADEMIC_YEAR','YY',year=year,year_digits=year_raw,end_year=ey,end_year_digits=er)
    if kind=='period':
        r=g['roman']; marker=g['period_marker'].casefold()
        if not _ROMAN_CANONICAL.fullmatch(r): raise ValueError('date_invalid_roman')
        vs=[_ROMAN_VALUE[c] for c in r]; n=sum(-v if i+1<len(vs) and v<vs[i+1] else v for i,v in enumerate(vs))
        c=Case.LOC if marker.endswith('ті') or (marker=='ст.' and re.search(r'(?<!\w)(?:у|в)'+S+r'\Z',left,re.I)) else Case.INS if marker.endswith('тям') else Case.DAT if marker.endswith('тю') else _case_for_day(left)
        return DateValue(raw,'MILLENNIUM' if marker.startswith(('тисяч','millennium')) else 'CENTURY','VALUE_MARKER',period=n,case=c)
    if kind=='decade':
        n=int(g['decade']); c={'роки':Case.NOM,'роках':Case.LOC,'років':Case.GEN}[g['decade_marker']]
        if n%10 or n==0 or (g['suffix']=='ті')!=(c==Case.NOM): raise ValueError('date_invalid_decade')
        return DateValue(raw,'DECADE','VALUE_MARKER',period=n,year_digits=g['decade'],case=c)
    if kind in ('year','bare_year'):
        c=_case_for_year(g['year_marker'],left) if kind=='year' else Case.LOC if re.search(r'(?<!\w)(?:у|в)'+S+r'\Z',left,re.I) else Case.NOM
        suffix=g.get('suffix')
        if suffix and not {'-й':c in (Case.NOM,Case.ACC),'-го':c==Case.GEN,'-му':c in (Case.DAT,Case.LOC)}[suffix]: raise ValueError('date_year_suffix_conflict')
        return validate_date(DateValue(raw,'YEAR','Y',year=year,year_digits=year_raw,case=c))
    day_raw=g.get('day'); month_raw=g.get('month'); order='DMY' if year_raw else 'DM'
    if kind in ('numeric','day_month'):
        # Dot notation is explicit DMY; slash uses the selected input locale.
        mdy=g['sep']=='/' and loc=='en-US'
        day_raw,month_raw=(g['b'],g['a']) if mdy else (g['a'],g['b'])
        order=('MDY' if year_raw else 'MD') if mdy else order
    elif kind=='iso': order='YMD'
    elif kind=='named_mdy': order='MDY' if year_raw else 'MD'
    elif kind in ('month_year','named_my'): order='MY'
    d=int(day_raw) if day_raw else None
    m=int(month_raw) if month_raw.isascii() and month_raw.isdigit() else MONTH_ALIASES[month_raw.casefold()]
    if m not in MONTHS: raise ValueError('date_invalid_month')
    c=_case_for_day(left)
    if d is None:
        if month_raw.casefold() in MONTH_ALIASES and re.search(r'(?<!\w)(?:у|в)'+S+r'\Z',left,re.I): c=Case.LOC
        elif re.search(r'(?<!\w)(?:у|в)'+S+r'\Z',left,re.I): c=Case.LOC
        elif month_raw.casefold()==MONTHS[m]['forms']['locative'] and month_raw.casefold()!=MONTHS[m]['forms']['nominative']: c=Case.LOC
    if g.get('suffix'):
        suffix=g['suffix']; expected='th' if 11<=d%100<=13 else {1:'st',2:'nd',3:'rd'}.get(d%10,'th')
        from ..verbalization.ordinal import ordinal
        if (suffix[0]=='-' and not ordinal(d,'n',case=c).endswith(suffix[1:])) or (suffix[0]!='-' and (loc=='uk-UA' or suffix!=expected)):
            raise ValueError('date_invalid_day_suffix')
    w=WEEKDAY_ALIASES[g['weekday'].casefold()] if g.get('weekday') else None
    end=int(g['end_day']) if g.get('end_day') else None
    typ='RANGE' if end is not None else 'FULL_DATE' if d is not None and year_raw else 'DAY_MONTH' if d is not None else 'MONTH_YEAR'
    external=bool(re.search(r'(?<!\w)від'+S+r'\Z',left,re.I))
    if end is not None and not external and _cue(left,'genitive_left'): raise ValueError('date_range_context_unresolved')
    v=DateValue(raw,typ,order,day=d,month=m,year=year,year_digits=year_raw,raw_day=day_raw,raw_month=month_raw,weekday=w,end_day=end,case=c,external_from=external)
    return validate_date(v)

def _rule(kind,priority):
    def pattern(locale,units): return PATS[kind]
    def parse(match,locale,units): return _parse(kind,match,locale,units)
    return RuleSpec('DATE.'+kind,'DATE',priority,pattern,parse,verbalize_date)

RULES=tuple(_rule(kind,430 if kind in ('academic','shared_range') else 410 if kind in ('iso','numeric','named_dmy','named_mdy','period','decade','year') else 400) for kind in PATS)

# Only supported DATE shape envelopes may release temporary DATE guards.
def calendar_spans(text,locale_id):
    for kind,pattern in COMPILED.items():
        for m in pattern.finditer(text):
            if _context_allowed(kind,m[0],text[:m.start()],locale_id):
                yield m.span()

# Keep unsupported calendar composites whole. Narrow coverage, not a universal
# recognizer of timestamps or arbitrary date ranges.
_ENDPOINT=rf'(?:{Y4}-[0-9]{{2}}-[0-9]{{2}}|{D}[./]{D}(?:[./]{Y})?|{D}{S}{MONTH}(?:{S}{Y})?)'
_DEFERRED=(
 (re.compile(r'(?<!\w)[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?(?!\w)'), 'deferred_machine_timestamp'),
 (re.compile(rf'{L}{_ENDPOINT}{O}[-–—]{O}{_ENDPOINT}{R}'), 'deferred_date_range'),
 (re.compile(rf'{L}{Y4}{O}[-–—]{O}{Y4}{S}(?:рр\.|роки|років)(?!\w)'), 'deferred_year_range'),
 (re.compile(rf'{L}[IVXLCDM]+{O}[-–—]{O}[IVXLCDM]+{S}(?:століття|ст\.)(?!\w)'), 'deferred_century_range'),
 (re.compile(r'(?<!\w)[0-9]{4}-(?:W[0-9]{2}-[0-9]|[0-9]{3})(?!\w)'), 'deferred_iso_calendar_extension'),
)

def deferred_regions(text,locale_id):
    from ..context.guards import ProtectedRegion
    return tuple(ProtectedRegion(m.start(),m.end(),reason) for pat,reason in _DEFERRED for m in pat.finditer(text)
                 if reason!='deferred_date_range' or '/' not in m[0] or bool(re.search(r'[./][0-9]{1,2}[./][0-9]{2,4}',m[0])) or _cue(text[:m.start()],'calendar_left'))
