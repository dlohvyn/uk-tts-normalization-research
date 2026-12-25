import re

from ...contracts import RuleDependencies
from ...structural_forms import (
    StructuralFormId as F,
)
from ...structural_forms import (
    is_decimal,
    numeric_operand_predicate,
    structural_form_guard,
)
from ..connectors import (
    _COLON,
    _COLON_RANGE_DASH,
    _COMMA,
    _DECIMAL_SEPARATOR,
    _DOT,
    _FRACTION_SEPARATOR,
    _FRACTION_SLASH,
    _GROUPING_SEPARATOR,
    _NUMERIC_SIGN,
    _RANGE_DASH,
    _all_tight,
    _all_whitespace,
    _attached_both,
    _attached_right,
)
from ..primitives import (
    _DIGIT,
    _DIGITS,
    _MEASUREMENT_AMOUNT,
    _NUMERIC,
    _SEQUENCE,
    _SYMBOL,
    _composition,
    _hypothesis,
    _length,
    _literal,
    _operand,
)


def _isolated_dot_decimal(context):
    start, end = context.operands[0].start, context.operands[-1].end
    text = context.static.source_text
    boundaries = context.static.boundaries
    has_previous_field = (
        start >= 2
        and text[start - 1] == "."
        and text[start - 2].isdecimal()
        and not boundaries.crosses(start - 2, start + 1)
        and not boundaries.is_blocked(start - 2, start)
    )
    has_next_field = (
        end + 1 < len(text)
        and text[end] == "."
        and text[end + 1].isdecimal()
        and not boundaries.crosses(end - 1, end + 2)
        and not boundaries.is_blocked(end, end + 2)
    )
    return not (has_previous_field or has_next_field)


def _unary_sign(context):
    start = context.operands[0].start
    boundaries = context.static.boundaries
    if (
        start == 0
        or boundaries.crosses(start - 1, start + 1)
        or boundaries.is_blocked(start - 1, start)
    ):
        return True
    previous = context.static.source_text[start - 1]
    return not (previous.isalnum() or previous in ")]}")


def _leading_decimal_start(context):
    start = context.operands[0].start
    if start == 0:
        return True
    previous = context.static.source_text[start - 1]
    return not (previous.isalnum() or previous in "._,")


def _different_grouping_and_decimal_separators(context):
    grouped = context.operands[0]
    separator = context.surface(1)
    if grouped.hypothesis is None:
        return True
    grouping = grouped.hypothesis.attributes.get("grouping_separator")
    return grouping is None or grouping != separator


def _same_grouping_separator(context):
    grouped = context.operands[0]
    return grouped.hypothesis is not None and grouped.hypothesis.attributes.get(
        "grouping_separator"
    ) == context.surface(1)


def _space_grouped_prefix(context):
    grouped = context.operands[0]
    return (
        grouped.hypothesis is not None and "grouping_separator" not in grouped.hypothesis.attributes
    )


def _grouping_separator(context):
    return {"grouping_separator": context.surface(1)}


def _script_digit(context, script):
    return context.operand.attributes.get(script, False) is True and "digit_value" in (
        context.operand.attributes
    )


def _script_number(context, script, form):
    if context.operand.hypothesis is not None:
        return context.operand.hypothesis.attributes.get("form") == form.value
    return _script_digit(context, script)


def _numeric_connector_rules():
    field = _length(1, 2, 3)
    small_field = _length(1, 2)
    final_field = _operand(
        (_DIGIT, _SEQUENCE),
        structural_form_guard(
            lambda ctx: (
                re.fullmatch(r"\d{1,2}(?:\.\d+)?", ctx.surface()) is not None
                and (ctx.operand.hypothesis is None or is_decimal(ctx))
            ),
            F.DECIMAL,
        ),
    )
    glyph = _operand((_SYMBOL,), lambda ctx: "fraction" in ctx.operand.attributes)
    unsigned = _operand(_NUMERIC.types, numeric_operand_predicate(allow_sign=False))
    colon_fields = _hypothesis(F.COLON_FIELDS)
    return (
        _composition(
            "dot_decimal",
            F.DECIMAL,
            (_DIGITS, _DOT, _DIGITS),
            _attached_both(1),
            _isolated_dot_decimal,
        ),
        _composition(
            "dot_decimal_hypothesis",
            F.DECIMAL,
            (_DIGITS, _DOT, _DIGITS),
            _attached_both(1),
            lambda ctx: not _isolated_dot_decimal(ctx),
            candidate=False,
        ),
        _composition(
            "grouped_decimal",
            F.DECIMAL,
            (_hypothesis(F.GROUPED), _DECIMAL_SEPARATOR, _DIGITS),
            _all_tight,
            _different_grouping_and_decimal_separators,
        ),
        _composition("slash_fraction", F.SLASH_FRACTION, (_DIGITS, _FRACTION_SEPARATOR, _DIGITS)),
        _composition(
            "mixed_slash_fraction",
            F.MIXED_FRACTION,
            (_DIGITS, _hypothesis(F.SLASH_FRACTION)),
            _all_whitespace,
        ),
        _composition(
            "mixed_glyph_fraction",
            F.MIXED_FRACTION,
            (_DIGITS, glyph),
            dependencies=RuleDependencies(required_features=("fraction",)),
        ),
        _composition(
            "signed_number",
            F.SIGNED_NUMBER,
            (_NUMERIC_SIGN, unsigned),
            _attached_right(0),
            _unary_sign,
        ),
        _composition("colon_pair", F.COLON_FIELDS, (field, _COLON, final_field)),
        _composition(
            "colon_triple", F.COLON_FIELDS, (field, _COLON, small_field, _COLON, final_field)
        ),
        _composition("colon_range", F.COLON_RANGE, (colon_fields, _COLON_RANGE_DASH, colon_fields)),
        _composition("percent", F.MEASUREMENT, (_MEASUREMENT_AMOUNT, _literal("%"))),
        _composition(
            "superscript_number",
            F.SUPERSCRIPT_NUMBER,
            (
                _operand(
                    (_SYMBOL, _SEQUENCE),
                    structural_form_guard(
                        lambda ctx: _script_number(ctx, "superscript", F.SUPERSCRIPT_NUMBER),
                        F.SUPERSCRIPT_NUMBER,
                    ),
                ),
                _operand((_SYMBOL,), lambda ctx: _script_digit(ctx, "superscript")),
            ),
            _all_tight,
        ),
        _composition(
            "subscript_number",
            F.SUBSCRIPT_NUMBER,
            (
                _operand(
                    (_SYMBOL, _SEQUENCE),
                    structural_form_guard(
                        lambda ctx: _script_number(ctx, "subscript", F.SUBSCRIPT_NUMBER),
                        F.SUBSCRIPT_NUMBER,
                    ),
                ),
                _operand((_SYMBOL,), lambda ctx: _script_digit(ctx, "subscript")),
            ),
            _all_tight,
        ),
        _composition(
            "unicode_script_fraction",
            F.SLASH_FRACTION,
            (
                _operand(
                    (_SYMBOL, _SEQUENCE),
                    structural_form_guard(
                        lambda ctx: _script_number(ctx, "superscript", F.SUPERSCRIPT_NUMBER),
                        F.SUPERSCRIPT_NUMBER,
                    ),
                ),
                _FRACTION_SLASH,
                _operand(
                    (_SYMBOL, _SEQUENCE),
                    structural_form_guard(
                        lambda ctx: _script_number(ctx, "subscript", F.SUBSCRIPT_NUMBER),
                        F.SUBSCRIPT_NUMBER,
                    ),
                ),
            ),
            _all_tight,
        ),
    )


def rules():
    return (
        _composition(
            "decimal", F.DECIMAL, (_DIGITS, _COMMA, _DIGITS), _attached_both(1), priority=100
        ),
        _composition(
            "leading_decimal",
            F.DECIMAL,
            (_DECIMAL_SEPARATOR, _DIGITS),
            _attached_right(0),
            _leading_decimal_start,
        ),
        _composition("group_pair", F.GROUPED, (_length(1, 2, 3), _length(3)), _all_whitespace),
        _composition(
            "group_extend",
            F.GROUPED,
            (_hypothesis(F.GROUPED), _length(3)),
            _all_whitespace,
            _space_grouped_prefix,
        ),
        _composition(
            "group_punctuated_pair",
            F.GROUPED,
            (_length(1, 2, 3), _GROUPING_SEPARATOR, _length(3)),
            _all_tight,
            builder=_grouping_separator,
        ),
        _composition(
            "group_punctuated_extend",
            F.GROUPED,
            (
                _hypothesis(F.GROUPED),
                _GROUPING_SEPARATOR,
                _length(3),
            ),
            _all_tight,
            _same_grouping_separator,
            builder=_grouping_separator,
        ),
        _composition(
            "leading_zero_pair",
            F.LEADING_ZERO_SEQUENCE,
            (_DIGITS, _DIGITS),
            _all_whitespace,
            lambda ctx: ctx.surface(0).startswith("0"),
        ),
        _composition(
            "leading_zero_extend",
            F.LEADING_ZERO_SEQUENCE,
            (_hypothesis(F.LEADING_ZERO_SEQUENCE), _DIGITS),
            _all_whitespace,
        ),
        _composition(
            "dot_pair", F.DOT_PAIR, (_DIGITS, _DOT, _DIGITS), _attached_both(1), candidate=False
        ),
        _composition("range", F.NUMERIC_RANGE, (_NUMERIC, _RANGE_DASH, _NUMERIC)),
        *_numeric_connector_rules(),
    )
