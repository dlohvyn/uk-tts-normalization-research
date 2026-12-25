"""Compose existing ordinal/cardinal morphology with the calendar lexicon."""
from .ordinal import ordinal
from .morphology import Case
from ..parsing.date import MONTHS, WEEKDAYS, DateValue

_YEAR_FORMS=('рік','року','року','рік','роком','році')
_CENTURY_FORMS=('століття','століття','століттю','століття','століттям','столітті')
_MILLENNIUM_FORMS=('тисячоліття','тисячоліття','тисячоліттю','тисячоліття','тисячоліттям','тисячолітті')

def _year(n,case=Case.GEN):
    return ordinal(n,'m',case=case,animate=False)+' '+_YEAR_FORMS[list(Case).index(case)]

def verbalize_date(v: DateValue):
    c=v.case
    if v.date_type=='YEAR': return _year(v.year,c)
    if v.date_type in ('CENTURY','MILLENNIUM'):
        forms=_CENTURY_FORMS if v.date_type=='CENTURY' else _MILLENNIUM_FORMS
        return ordinal(v.period,'n',case=c,animate=False)+' '+forms[list(Case).index(c)]
    if v.date_type=='DECADE':
        return ordinal(v.period,None,number='plural',case=c,animate=False)+' '+('роки' if c in (Case.NOM,Case.ACC) else 'років' if c==Case.GEN else 'роках')
    if v.date_type=='ACADEMIC_YEAR':
        return ordinal(v.year,'m',case=c,animate=False)+' — '+ordinal(v.end_year,'m',case=c,animate=False)+' навчальний рік'
    parts=[]
    if v.weekday is not None:
        if c not in (Case.NOM,Case.ACC): raise ValueError('date_weekday_oblique_unimplemented')
        parts.append(WEEKDAYS[v.weekday]['name']+',')
    if v.end_day is not None:
        parts.append(('' if v.external_from else 'від ')+ordinal(v.day,'n',case=Case.GEN)+' до '+ordinal(v.end_day,'n',case=Case.GEN))
    elif v.day is not None: parts.append(ordinal(v.day,'n',case=c))
    if v.month is not None:
        parts.append(MONTHS[v.month]['forms'][('genitive' if v.day is not None else c.value)])
    if v.year_digits is not None: parts.append(_year(int(v.year_digits)))
    return ' '.join(parts)
