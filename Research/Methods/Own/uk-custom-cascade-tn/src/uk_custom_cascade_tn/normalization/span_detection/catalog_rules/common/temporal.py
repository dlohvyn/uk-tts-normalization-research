"""Date, clock-field and timezone composition over existing numeric hypotheses."""

from ...structural_forms import StructuralFormId as F
from ..connectors import (
    _COLON,
    _COLON_RANGE_DASH,
    _HYPHEN,
    _NUMERIC_SIGN,
    _all_tight,
    _horizontal_or_tight,
)
from ..primitives import _WORD, _composition, _hypothesis, _hypothesis_shape, _length, _operand
from .electronic_parts._shared import nearby

_DATE = _hypothesis(F.NUMERIC_FIELD_SEQUENCE, F.NUMERIC_DATE, F.LEXICAL_DATE, F.YEAR_EXPRESSION)


def _word(*surfaces):
    return _operand((_WORD,), lambda ctx: ctx.surface() in surfaces)


def _horizontal(context):
    return all(_horizontal_or_tight(context.gap(i)) for i in range(len(context.operands) - 1))


def _clock_edge(context):
    # A following zone marker is allowed, but another attached colon field is not.
    return nearby(context.static, context.operands[-1].end, 0) != ":"


def _colon_run_start(context):
    return nearby(context.static, context.operands[0].start, -1) != ":"


def rules():
    short = _length(1, 2)
    year = _length(4)
    clock = _hypothesis_shape(F.COLON_FIELDS, r"\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?")
    local_clock = _hypothesis_shape(F.COLON_FIELDS, r"\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?")
    offset_field = _hypothesis_shape(F.COLON_FIELDS, r"\d{2}:\d{2}")
    triple = _hypothesis_shape(F.COLON_FIELDS, r"\d{1,2}:\d{1,2}:\d{1,2}")
    iso_date = _hypothesis_shape(F.NUMERIC_FIELD_SEQUENCE, r"\d{4}-\d{2}-\d{2}")
    iso_time = _hypothesis(F.ISO_TIME)
    iso_datetime = _hypothesis(F.ISO_DATETIME)
    offset = _hypothesis(F.UTC_OFFSET)
    timezone = _word("UTC", "GMT")

    return (
        _composition(
            "temporal_hyphen_date_year_first",
            F.NUMERIC_FIELD_SEQUENCE,
            (year, _HYPHEN, short, _HYPHEN, short),
            _all_tight,
        ),
        _composition(
            "temporal_hyphen_date_year_last",
            F.NUMERIC_FIELD_SEQUENCE,
            (short, _HYPHEN, short, _HYPHEN, year),
            _all_tight,
        ),
        _composition(
            "temporal_date_range", F.DATE_RANGE, (_DATE, _COLON_RANGE_DASH, _DATE), _horizontal
        ),
        _composition(
            "temporal_colon_four_fields",
            F.COLON_FIELDS,
            (triple, _COLON, short),
            _all_tight,
            _colon_run_start,
            _clock_edge,
        ),
        _composition("temporal_iso_time", F.ISO_TIME, (_word("T"), clock), _all_tight, _clock_edge),
        _composition("temporal_iso_datetime", F.ISO_DATETIME, (iso_date, iso_time), _all_tight),
        _composition(
            "temporal_utc_offset",
            F.UTC_OFFSET,
            (_NUMERIC_SIGN, offset_field),
            _all_tight,
            _clock_edge,
            candidate=False,
        ),
        _composition("temporal_named_offset", F.TIMEZONE, (timezone, offset), _all_tight),
        _composition("temporal_iso_zoned_time", F.ZONED_TIME, (iso_time, offset), _all_tight),
        _composition("temporal_iso_zulu_time", F.ZONED_TIME, (iso_time, _word("Z")), _all_tight),
        _composition(
            "temporal_iso_zoned_datetime",
            F.ISO_DATETIME,
            (iso_date, _hypothesis(F.ZONED_TIME)),
            _all_tight,
        ),
        _composition(
            "temporal_named_zoned_clock",
            F.ZONED_TIME,
            (local_clock, _hypothesis(F.TIMEZONE)),
            _colon_run_start,
            _horizontal,
        ),
        _composition(
            "temporal_iso_range",
            F.COLON_RANGE,
            (
                _hypothesis(F.ISO_TIME, F.ZONED_TIME),
                _COLON_RANGE_DASH,
                _hypothesis(F.ISO_TIME, F.ZONED_TIME),
            ),
            _horizontal,
        ),
        _composition(
            "temporal_datetime_range",
            F.DATE_RANGE,
            (iso_datetime, _COLON_RANGE_DASH, iso_datetime),
            _horizontal,
        ),
    )
