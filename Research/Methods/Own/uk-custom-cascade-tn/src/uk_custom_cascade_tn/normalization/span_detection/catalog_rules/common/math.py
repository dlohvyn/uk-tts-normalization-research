import re

from ...contracts import RuleDependencies
from ...structural_forms import (
    NUMERIC_FORM_IDS,
    has_structural_form,
    hypothesis_has_form,
    is_delimited_fields,
    is_numeric_operand,
    structural_form_guard,
)
from ...structural_forms import (
    StructuralFormId as F,
)
from ..connectors import _all_tight, _attached_left, _matching_delimiters
from ..primitives import (
    _DIGIT,
    _NUMERIC,
    _SEQUENCE,
    _SYMBOL,
    _WORD,
    _composition,
    _hypothesis,
    _length,
    _literal,
    _operand,
)

_MATH_OPERATORS = ("+", "-", "−", "×", "*", "÷", "/", "=", "<", ">", "≤", "≥", "≠", "≈", "^")

_MATH_DELIMITERS = {"(": ")", "[": "]", "{": "}"}
SCIENTIFIC = re.compile(
    r"([+\-−]?(?:[0-9]{1,9}(?:[.,][0-9]{1,12})?|[.,][0-9]{1,12}))([eE])([+\-−]?[0-9]{1,3})"
)


def _scientific_boundary(ctx):
    start, end = ctx.operands[0].start, ctx.operands[-1].end
    text = ctx.static.source_text
    left, right = text[max(0, start - 2) : start], text[end : end + 2]
    if left and (left[-1].isalnum() or left[-1] in "_+-−"):
        return False
    if len(left) == 2 and left[0].isdigit() and left[1] in ".,":
        return False
    if right and (right[0].isalnum() or right[0] == "_"):
        return False
    if len(right) == 2 and right[0] in ".," and right[1].isdigit():
        return False
    return SCIENTIFIC.fullmatch(text[start:end]) is not None


def _math_operand(context):
    operand = context.operand
    if is_numeric_operand(context):
        return True
    if operand.hypothesis is not None:
        return has_structural_form(context, F.MATH_GROUP, F.MATH_POWER) or is_delimited_fields(
            context
        )
    surface = context.surface()
    return operand.type is _WORD and len(surface) == 1 and surface.isalpha()


def _explicit_division(context):
    if context.surface(1) != "/":
        return True
    left, _, right = context.operands
    if left.type is right.type is _DIGIT:
        gaps = (context.gap(0), context.gap(1))
        if not any(gap.isspace() for gap in gaps):
            return False  # Tight digit/slash/digit syntax keeps the fraction-only reading.
    return right.hypothesis is None or not hypothesis_has_form(right.hypothesis, F.SLASH_FRACTION)


def _math_rules():
    operand = _operand(
        _NUMERIC.types,
        structural_form_guard(
            _math_operand,
            *NUMERIC_FORM_IDS,
            F.SIGNED_NUMBER,
            F.MATH_GROUP,
            F.MATH_POWER,
            F.COLON_FIELDS,
        ),
    )
    operator = _literal(*_MATH_OPERATORS)
    expression = _hypothesis(F.MATH_EXPRESSION)
    exponent = _operand(
        (_SYMBOL, _SEQUENCE),
        structural_form_guard(
            lambda ctx: (
                ctx.operand.attributes.get("superscript", False)
                if ctx.operand.hypothesis is None
                else has_structural_form(ctx, F.SUPERSCRIPT_NUMBER)
            ),
            F.SUPERSCRIPT_NUMBER,
        ),
    )
    division_guard = structural_form_guard(_explicit_division, F.SLASH_FRACTION)
    mantissa = _operand(
        (_DIGIT, _SEQUENCE),
        structural_form_guard(is_numeric_operand, *NUMERIC_FORM_IDS, F.SIGNED_NUMBER),
    )
    marker = _operand((_WORD,), lambda ctx: ctx.surface() in {"e", "E"})
    digits = _length(1, 2, 3)
    return (
        _composition(
            "math_scientific",
            F.MATH_EXPRESSION,
            (mantissa, marker, digits),
            _all_tight,
            _scientific_boundary,
        ),
        _composition(
            "math_scientific_signed",
            F.MATH_EXPRESSION,
            (mantissa, marker, _literal("+", "-", "−"), digits),
            _all_tight,
            _scientific_boundary,
        ),
        _composition(
            "math_binary", F.MATH_EXPRESSION, (operand, operator, operand), division_guard
        ),
        _composition(
            "math_extend", F.MATH_EXPRESSION, (expression, operator, operand), division_guard
        ),
        _composition(
            "math_group",
            F.MATH_GROUP,
            (_literal(*_MATH_DELIMITERS), expression, _literal(*_MATH_DELIMITERS.values())),
            _matching_delimiters(_MATH_DELIMITERS),
        ),
        _composition(
            "math_superscript",
            F.MATH_POWER,
            (operand, exponent),
            _attached_left(1),
            dependencies=RuleDependencies(required_features=("superscript",)),
        ),
    )


def rules():
    return _math_rules()
