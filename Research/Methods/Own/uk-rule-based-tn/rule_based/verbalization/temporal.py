"""Explicit Ukrainian readings; no implicit conversion or dropped components."""
from dataclasses import replace
from ..parsing.temporal import NOUNS, TimeValue, DurationValue, TemporalRange
from .ordinal import ordinal
from .quantity import verbalize_quantity, verbalize_count
from .morphology import Case
from .cardinal import cardinal

def verbalize_time(v,*,variant='EXPLICIT'):
    case=v.case
    h=ordinal(v.hour,'f',case=case)
    if variant not in ('EXPLICIT','COMPACT'): raise ValueError('unsupported_clock_variant')
    if variant=='COMPACT':
        if case!=Case.NOM or v.second is not None or v.day_period is not None: raise ValueError('unsupported_compact_clock_context')
        if v.minute is None:return h
        if v.minute==0:return h+' рівно'
        return h+' '+('нуль ' if v.minute<10 else '')+cardinal(v.minute)
    h+=' '+NOUNS['hour'].form('singular',case.value)
    # Explicit AM/PM localization; 12 AM/PM must remain distinct. Word periods preserved.
    periods={'AM':'ночі' if v.hour==12 or v.hour<5 else 'ранку','PM':'дня' if v.hour==12 or v.hour<6 else 'вечора','MORNING':'ранку','AFTERNOON':'дня','EVENING':'вечора','NIGHT':'ночі'}
    out=[h]
    if v.day_period and v.hour==12:out.append(periods[v.day_period])
    # O/ob clock constructions use direct minute/second quantities.
    component_case=Case.NOM if case in (Case.LOC,Case.ACC) else case
    for n,k in ((v.minute,'minute'),(v.second,'second')):
        if n is not None:out.append(verbalize_count(n,NOUNS[k],case=component_case))
    if v.day_period and v.hour!=12:out.append(periods[v.day_period])
    return ' '.join(out)

def verbalize_duration(v):return ' '.join(verbalize_quantity(n,NOUNS[k],case=v.case) for n,k in v.components)

def verbalize_temporal(v):
    if isinstance(v,TimeValue):return verbalize_time(v)
    if isinstance(v,DurationValue):return verbalize_duration(v)
    if not isinstance(v,TemporalRange):raise TypeError('expected_temporal_value')
    a,b=replace(v.lower,case=Case.GEN),replace(v.upper,case=Case.GEN)
    prefix='' if v.external_from else ('з ' if isinstance(a,TimeValue) else 'від ')
    if v.shared_unit:
        # Genitive numeral alone; unit appears with upper bound.
        from .cardinal import verbalize_cardinal
        from .decimal import verbalize_decimal
        from .fraction import verbalize_fraction
        n,k=a.components[0]
        if n.number_type=='CARDINAL':left=verbalize_cardinal(n,case=Case.GEN,gender=NOUNS[k].gender)
        elif n.number_type=='DECIMAL':left=verbalize_decimal(n,case=Case.GEN)
        else:left=verbalize_fraction(n,case=Case.GEN)
    else:left=verbalize_temporal(a)
    return prefix+left+' до '+verbalize_temporal(b)
