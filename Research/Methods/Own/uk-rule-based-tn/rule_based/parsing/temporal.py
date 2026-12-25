"""Shared exact semantic models; clock and elapsed time remain distinct."""
from dataclasses import dataclass
from fractions import Fraction
from ..resources import ROOT, read_json, load_nouns, load_units
from ..verbalization.morphology import Case
from .numeric import NumericValue, MAX_INTEGER_DIGITS

REGISTRY=read_json(ROOT/'temporal.json')
NOUNS=dict(load_nouns()); NOUNS['second']=load_units()['с'].noun
UNITS={k:tuple(sorted(set(v)|{f for p in NOUNS[k].paradigm.values() for f in p.values()})) for k,v in REGISTRY['units'].items()}
ALIASES={a.casefold():k for k,vs in UNITS.items() for a in vs}
PERIODS={a.casefold():k for k,vs in REGISTRY['periods'].items() for a in vs}
FIXED={'hour':3600,'minute':60,'second':1,'millisecond':Fraction(1,1000)}

@dataclass(frozen=True)
class TimeValue:
    original:str
    raw_hour:str
    raw_minute:str|None=None
    raw_second:str|None=None
    day_period:str|None=None
    case:Case=Case.NOM
    def __post_init__(self):
        if not 0<=self.hour<24 or (self.day_period and not 1<=self.hour<=12): raise ValueError('clock_hour_out_of_range')
        if any(x is not None and not 0<=x<=59 for x in (self.minute,self.second)): raise ValueError('clock_subordinate_out_of_range')
        if self.raw_second is not None and self.raw_minute is None: raise ValueError('clock_missing_minute')
        if self.day_period not in (None,*REGISTRY['periods']): raise ValueError('unknown_day_period')
    @property
    def hour(self): return int(self.raw_hour)
    @property
    def minute(self): return None if self.raw_minute is None else int(self.raw_minute)
    @property
    def second(self): return None if self.raw_second is None else int(self.raw_second)
    @property
    def resolved_hour_24(self):
        if self.day_period=='AM': return self.hour%12
        if self.day_period=='PM': return self.hour%12+12
        if self.day_period is None: return self.hour
        # Only the explicitly reviewed evening/morning conventions; no blanket conversion of word periods.
        if self.day_period=='EVENING' and 1<=self.hour<=11: return self.hour+12
        if self.day_period=='MORNING' and 1<=self.hour<=11: return self.hour
        return None
    def attributes(self):
        return dict(original=self.original,hour=self.hour,minute=self.minute,second=self.second,raw_hour=self.raw_hour,raw_minute=self.raw_minute,raw_second=self.raw_second,hour_cycle='H12' if self.day_period else 'H24',day_period=self.day_period,resolved_hour_24=self.resolved_hour_24,case=self.case.value,reading_mode='CLOCK_TIME')

@dataclass(frozen=True)
class DurationValue:
    original:str
    components:tuple
    duration_format:str='UNITS'
    case:Case=Case.NOM
    def __post_init__(self):
        keys=[k for v,k in self.components]; order=list(UNITS)
        if not keys or len(set(keys))!=len(keys) or keys!=sorted(keys,key=order.index): raise ValueError('duration_noncanonical_units')
        if any(v.sign for v,k in self.components): raise ValueError('signed_duration_deferred')
        if self.duration_format not in ('UNITS','HM','MS','HMS'): raise ValueError('unknown_duration_format')
        # Reject nonstandard carry rather than repair; standalone 90 min is valid.
        for i,(v,k) in enumerate(self.components):
            if i and k in ('minute','second','millisecond') and v.exact >= (1000 if k=='millisecond' else 60): raise ValueError('duration_nonstandard_subordinate')
    @property
    def total_seconds(self):
        if any(k not in FIXED for v,k in self.components): return None
        return sum((Fraction(v.exact)*FIXED[k] for v,k in self.components),Fraction())
    def attributes(self):
        return dict(duration_format=self.duration_format,components=[{'unit':k,**v.attributes()} for v,k in self.components],total_seconds=None if self.total_seconds is None else str(self.total_seconds),case=self.case.value)

def positional_duration(raw,fmt,case=Case.NOM):
    strings=raw.split(':'); keys={'HM':('hour','minute'),'MS':('minute','second'),'HMS':('hour','minute','second')}[fmt]
    if len(strings)!=len(keys) or any(len(s)>MAX_INTEGER_DIGITS or not s.isascii() or not s.isdigit() for s in strings): raise ValueError('invalid_positional_duration')
    if any(len(s)!=2 for s in strings[1:]): raise ValueError('duration_subordinate_width')
    return DurationValue(raw,tuple((NumericValue(int(s),original=s),k) for s,k in zip(strings,keys)),fmt,case)

@dataclass(frozen=True)
class TemporalRange:
    original:str
    lower:TimeValue|DurationValue
    upper:TimeValue|DurationValue
    external_from:bool=False
    shared_unit:bool=False
    shared_period:bool=False
    def attributes(self): return dict(range=True,lower=self.lower.attributes(),upper=self.upper.attributes(),shared_unit=self.shared_unit,shared_period=self.shared_period)
