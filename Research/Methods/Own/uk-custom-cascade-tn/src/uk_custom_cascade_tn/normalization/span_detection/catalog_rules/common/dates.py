from ...structural_forms import StructuralFormId as F
from ..connectors import _DOT, _all_tight, _attached_both
from ..primitives import _composition, _hypothesis, _length, _literal


def _day_month_year(day, month, year):
    return (
        1 <= len(day) <= 2
        and 1 <= len(month) <= 2
        and len(year) == 4
        and all(field.isdecimal() for field in (day, month, year))
        and 1 <= int(day) <= 31
        and 1 <= int(month) <= 12
        and int(year) > 0
    )


def _date(context):
    first, last = context.operands[0], context.operands[-1]
    parts = context.static.source_text[first.start : last.end].split(".")
    return len(parts) == 3 and _day_month_year(*parts)


def _numeric_fields(context):
    parts = (*context.surface(0).split(context.surface(1)), context.surface(2))
    if len(parts) == 3 and all(field.isdecimal() for field in parts):
        return parts
    return ()


def _calendar_width_fields(context):
    widths = tuple(map(len, _numeric_fields(context)))
    if len(widths) != 3 or widths[1] not in (1, 2):
        return False
    first, _, last = widths
    return (first == 4 and last in (1, 2)) or (last == 4 and first in (1, 2))


def _delimited_date(context):
    parts = _numeric_fields(context)
    return bool(parts) and (
        _day_month_year(*reversed(parts)) or (context.surface(1) == "/" and _day_month_year(*parts))
    )


def rules():
    short = _length(1, 2)
    date_pair = _hypothesis(F.DOT_PAIR)
    field = _length(1, 2, 4)
    fields = (_hypothesis(F.DOT_PAIR, F.SLASH_PAIR), _literal(".", "/"), field)
    return (
        _composition(
            "date_direct",
            F.NUMERIC_DATE,
            (short, _DOT, short, _DOT, _length(4)),
            _all_tight,
            _date,
            priority=110,
        ),
        _composition(
            "date_left_pair", F.NUMERIC_DATE, (date_pair, _DOT, _length(4)), _all_tight, _date
        ),
        _composition(
            "date_right_pair", F.NUMERIC_DATE, (short, _DOT, date_pair), _all_tight, _date
        ),
        _composition(
            "slash_pair",
            F.SLASH_PAIR,
            (field, _literal("/"), field),
            _attached_both(1),
            candidate=False,
        ),
        _composition(
            "numeric_field_sequence",
            F.NUMERIC_FIELD_SEQUENCE,
            fields,
            _attached_both(1),
            _calendar_width_fields,
        ),
        _composition(
            "date_delimited",
            F.NUMERIC_DATE,
            fields,
            _attached_both(1),
            _delimited_date,
        ),
    )
