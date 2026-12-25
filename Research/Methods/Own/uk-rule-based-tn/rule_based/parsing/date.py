"""Calendar value model and Gregorian validation (no current-date inference)."""
from dataclasses import dataclass, asdict
from calendar import monthrange
from ..resources import ROOT, read_json
from ..verbalization.morphology import Case

REGISTRY = read_json(ROOT / 'calendar.json')
MONTHS = {m['id']: m for m in REGISTRY['months']}
WEEKDAYS = {w['id']: w for w in REGISTRY['weekdays']}
assert set(MONTHS)==set(range(1,13)) and set(WEEKDAYS)==set(range(7))
MONTH_ALIASES = {s.casefold(): m['id'] for m in MONTHS.values() for s in (*m['forms'].values(),*m['aliases_uk'],*m['aliases_en'])}
WEEKDAY_ALIASES = {s.casefold():w['id'] for w in WEEKDAYS.values() for s in w['aliases']}

@dataclass(frozen=True)
class DateValue:
    original: str
    date_type: str
    date_order: str
    day: int | None = None
    month: int | None = None
    year: int | None = None
    year_digits: str | None = None
    raw_day: str | None = None
    raw_month: str | None = None
    weekday: int | None = None
    period: int | None = None
    end_year: int | None = None
    end_year_digits: str | None = None
    end_day: int | None = None
    case: Case = Case.NOM
    external_from: bool = False

    def attributes(self):
        return {**asdict(self), 'case':self.case.value, 'calendar':'GREGORIAN', 'reading_mode':'CALENDAR_DATE'}


def validate_date(value: DateValue):
    if value.year is not None and not 1<=value.year<=9999:
        raise ValueError('date_year_out_of_scope')
    if value.month is not None:
        if value.month not in MONTHS: raise ValueError('date_invalid_month')
        # Partial dates allow Feb 29; short years retain ambiguity of century.
        y=value.year if value.year is not None else (2000+int(value.year_digits) if value.year_digits else 2000)
        for d in (value.day,value.end_day):
            if d is not None and not 1<=d<=monthrange(y,value.month)[1]:
                raise ValueError('date_invalid_day')
    if value.end_day is not None and value.day>value.end_day:
        raise ValueError('date_descending_shared_month_range')
    return value
