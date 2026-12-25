"""Telephone-like structures over anchored digits and selected numeric hypotheses."""

import re

from ...structural_forms import StructuralFormId as F
from ...structural_forms import has_structural_form, hypothesis_has_form, structural_form_guard
from ..connectors import _COLON, _DOT, _HYPHEN, _all_tight, _horizontal_or_tight
from ..primitives import (
    _DIGIT,
    _SEQUENCE,
    _WORD,
    _composition,
    _hypothesis,
    _length,
    _literal,
    _operand,
    _shape,
)
from .dates import _calendar_width_fields
from .electronic_parts._shared import end_of_run, nearby, word_char

_MAX_DIGITS = 15
_MAX_GROUPS = 7
_DIGIT_RUN = re.compile(r"\d+")
_DASHES = "-‐‑–"
_CONNECTOR = _literal(*(_DASHES + "."))
_PAIR_FORMS = (F.GROUPED, F.LEADING_ZERO_SEQUENCE, F.NUMERIC_RANGE, F.DOT_PAIR)
_SPACE_LAYOUTS = {(2, 3), (3, 3), (2, 3, 4), (3, 3, 4)}
_SHORT_DASH_PAIR = re.compile(rf"\d{{2,4}}[{re.escape(_DASHES)}]\d{{2,4}}")


def _surface(ctx):
    return ctx.static.source_text[ctx.operands[0].start : ctx.operands[-1].end]


def _start(ctx):
    start = ctx.operands[0].start
    previous = nearby(ctx.static, start, -1)
    if word_char(previous) or (previous and previous in _DASHES + "+_"):
        return False
    return previous != "." or not word_char(nearby(ctx.static, start, -2))


def _end(ctx):
    return end_of_run(ctx.static, ctx.operands[-1].end, _DASHES + "_", ".")


def _bounded(ctx):
    fields = _DIGIT_RUN.findall(_surface(ctx))
    return len(fields) <= _MAX_GROUPS and sum(map(len, fields)) <= _MAX_DIGITS


def _space_fields(left, fields, width):
    if left.startswith(("+", "(")):
        return True
    if fields[0] in {"00", "011"}:
        return width <= 3 if len(fields) == 1 else (width >= 2 or len(fields) == 2)
    if fields[0].startswith("0"):
        return len(fields[0]) >= 3 and min(map(len, fields)) >= 2 and width >= 2
    return (*map(len, fields), width) in _SPACE_LAYOUTS


def _followed_by_group(ctx, left, fields):
    last = ctx.operands[-1]
    static = ctx.static
    if len(fields) == _MAX_GROUPS or last.token_end == len(static.tokens):
        return False
    next_token = static.tokens[last.token_end]
    width = next_token.end - next_token.start
    gap = static.source_text[last.end : next_token.start]
    return (
        next_token.type is _DIGIT
        and 1 <= width <= 4
        and sum(map(len, fields)) + width <= _MAX_DIGITS
        and bool(gap)
        and _horizontal_or_tight(gap)
        and _space_fields(left, fields, width)
        and not static.boundaries.crosses(last.end - 1, next_token.end)
        and not static.boundaries.is_blocked(last.end, next_token.end)
    )


def _complete_groups(ctx):
    if not _end(ctx):
        return False
    surface = _surface(ctx)
    fields = _DIGIT_RUN.findall(surface)
    if (
        (surface.startswith(("+", "(", "0")) or fields[0] == "011")
        and not any(marker in surface for marker in _DASHES + ".")
        and _followed_by_group(ctx, surface, fields)
    ):
        return False
    return _group_shape(surface, fields)


def _group_shape(surface, fields):
    widths = tuple(map(len, fields))
    count = sum(widths)
    if "." in surface and len(fields) < 3:
        return False
    if surface.startswith(("+", "(")) or (fields[0] in {"00", "011"} and len(fields) >= 3):
        return count >= 7 and len(fields) >= 2
    if any(dash in surface for dash in _DASHES):
        if len(fields) == 2:
            return widths in {(3, 4), (4, 4)} or (fields[0].startswith("0") and min(widths) >= 2)
        return count >= 6 and min(widths) >= 2
    if "." in surface:
        return count >= 6 and min(widths) >= 2 and widths not in {(2, 2, 4), (4, 2, 2)}
    if fields[0].startswith("0"):
        return widths[0] >= 3 and len(fields) >= 3 and count >= 7 and min(widths) >= 2
    return widths in {(2, 3, 4), (3, 3, 4)}


def _reusable_pair(ctx):
    surface = ctx.surface()
    fields = _DIGIT_RUN.findall(surface)
    if (
        len(fields) != 2
        or not all(1 <= len(field) <= 4 for field in fields)
        or not surface.startswith(fields[0])
        or not surface.endswith(fields[1])
    ):
        return False
    gap = surface[len(fields[0]) : -len(fields[1])]
    return (len(gap) == 1 and gap in _DASHES + ".") or (bool(gap) and _horizontal_or_tight(gap))


def _horizontal_gap(ctx):
    gap = ctx.gap(0)
    left = ctx.surface(0)
    return (
        (bool(gap) or left.endswith(")"))
        and _horizontal_or_tight(gap)
        and not any(marker in left for marker in _DASHES + ".")
    )


def _short_prefix(ctx):
    return ctx.surface().startswith("+") and 2 <= len(ctx.surface()) <= 4


def _append_field(ctx):
    left, field = ctx.surface(0), ctx.surface(-1)
    fields = _DIGIT_RUN.findall(left)
    if any(len(part) > 4 for part in fields):
        return False
    if len(field) > 4 and not (
        left.endswith(")") or hypothesis_has_form(ctx.operands[0].hypothesis, F.SIGNED_NUMBER)
    ):
        return False
    if len(ctx.operands) == 2:
        return _space_fields(left, fields, len(field))
    delimiter = ctx.surface(1)
    if delimiter == "." and ctx.operands[0].type is _DIGIT:
        return False  # A tight bare pair already has a dot_pair producer.
    if _calendar_width_fields(ctx):
        return False
    return not (
        (delimiter == "." and any(dash in left for dash in _DASHES))
        or (delimiter != "." and "." in left)
    )


def _group_start_operand(ctx):
    if ctx.operand.hypothesis is None:
        return 1 <= len(ctx.surface()) <= 4
    if has_structural_form(ctx, F.SIGNED_NUMBER):
        return _short_prefix(ctx)
    return has_structural_form(ctx, F.TELEPHONE_AREA, F.TELEPHONE_GROUPS) or (
        has_structural_form(ctx, *_PAIR_FORMS) and _reusable_pair(ctx)
    )


def _group_rules():
    prefix = _operand((_SEQUENCE,), structural_form_guard(_short_prefix, F.SIGNED_NUMBER))
    area = _hypothesis(F.TELEPHONE_AREA)
    digit = _length(1, 2, 3, 4)
    subscriber = _length(*range(1, 13))
    left = _operand(
        (_DIGIT, _SEQUENCE),
        structural_form_guard(
            _group_start_operand,
            F.SIGNED_NUMBER,
            F.TELEPHONE_AREA,
            F.TELEPHONE_GROUPS,
            *_PAIR_FORMS,
        ),
    )
    steps = (
        ("space", (left, subscriber), (_horizontal_gap, _append_field)),
        ("delimiter", (left, _CONNECTOR, subscriber), (_all_tight, _append_field)),
    )
    return (
        _composition(
            "telephone_area",
            F.TELEPHONE_AREA,
            (_literal("("), digit, _literal(")")),
            _all_tight,
            candidate=False,
        ),
        _composition(
            "telephone_groups_area_prefix",
            F.TELEPHONE_GROUPS,
            (prefix, area),
            lambda ctx: _horizontal_or_tight(ctx.gap(0)),
            _start,
            candidate=False,
        ),
        *(
            rule
            for name, pattern, guards in steps
            for rule in (
                _composition(
                    f"telephone_groups_{name}",
                    F.TELEPHONE_GROUPS,
                    pattern,
                    *guards,
                    _start,
                    _bounded,
                    _complete_groups,
                ),
                _composition(
                    f"telephone_groups_{name}_prefix",
                    F.TELEPHONE_GROUPS,
                    pattern,
                    *guards,
                    _start,
                    _bounded,
                    lambda ctx: not _complete_groups(ctx),
                    candidate=False,
                ),
            )
        ),
    )


def _body_operand(ctx, minimum, *, complete_groups):
    surface = ctx.surface()
    if has_structural_form(ctx, F.TELEPHONE_GROUPS):
        return (
            not complete_groups
            or _SHORT_DASH_PAIR.fullmatch(surface) is not None
            or _group_shape(surface, _DIGIT_RUN.findall(surface))
        )
    surface = surface.removeprefix("+")
    return minimum <= len(surface) <= _MAX_DIGITS and surface.isdecimal()


def _body(minimum, *, complete_groups=False):
    return _operand(
        (_DIGIT, _SEQUENCE),
        structural_form_guard(
            lambda ctx: _body_operand(ctx, minimum, complete_groups=complete_groups),
            F.SIGNED_NUMBER,
            F.TELEPHONE_GROUPS,
        ),
    )


def _extension_gaps(ctx):
    marker = ctx.surface(1).casefold()
    before = ctx.gap(0)
    return (
        _horizontal_or_tight(before)
        and (bool(before) or marker == "x")
        and (len(ctx.operands) == 3 or ctx.gap(1) == "")
        and _horizontal_or_tight(ctx.gap(len(ctx.operands) - 2))
    )


def _extension_rules():
    marker = _operand((_WORD,), _shape(r"(?i:ext|x|доб|дод)"))
    number = _length(1, 2, 3, 4, 5, 6)
    return tuple(
        _composition(
            f"telephone_extension{suffix}",
            F.TELEPHONE_EXTENSION,
            (_body(3, complete_groups=True), marker, *punctuation, number),
            _extension_gaps,
            _start,
            _end,
        )
        for suffix, punctuation in (("", ()), ("_dotted", (_DOT,)))
    )


def _uri_body(ctx):
    surface = ctx.surface(2)
    return surface[-1].isdecimal() and all(char in "+0123456789-.()" for char in surface)


def _global_uri_body(ctx):
    body = ctx.surface(2)
    return body.startswith("+") and (
        len(body) > 4 or not _followed_by_group(ctx, body, _DIGIT_RUN.findall(body))
    )


def _uri_end(ctx):
    return end_of_run(ctx.static, ctx.operands[-1].end, "-_+=/?#%&(", ".;:")


def _local_uri(ctx):
    return not ctx.surface(0)[4:].startswith("+") and ";" not in ctx.surface(0)


def _uri_extension_base(ctx):
    return ctx.surface(0)[4:].startswith("+") or ";" in ctx.surface(0)


def _uri_rules():
    uri = _hypothesis(F.TELEPHONE_URI)
    semicolon, equals = _literal(";"), _literal("=")
    scheme = _operand((_WORD,), _shape(r"(?i:tel)"))
    context_value = _operand(
        (_SEQUENCE,),
        structural_form_guard(
            lambda ctx: (
                ctx.surface().isascii()
                and (
                    ctx.operand.hypothesis.attributes["form"] in {F.DOMAIN_HOST, F.DOMAIN_NAME}
                    or (
                        2 <= len(ctx.surface()) <= _MAX_DIGITS + 1
                        and ctx.surface().startswith("+")
                        and ctx.surface()[1:].isdecimal()
                    )
                )
            ),
            F.SIGNED_NUMBER,
            F.DOMAIN_HOST,
            F.DOMAIN_NAME,
        ),
    )
    base = (scheme, _COLON, _body(1))
    context = (
        uri,
        semicolon,
        _operand((_WORD,), _shape(r"(?i:phone)")),
        _HYPHEN,
        _operand((_WORD,), _shape(r"(?i:context)")),
        equals,
        context_value,
    )
    return (
        _composition(
            "telephone_uri",
            F.TELEPHONE_URI,
            base,
            _all_tight,
            _start,
            _uri_body,
            _global_uri_body,
            _uri_end,
        ),
        _composition(
            "telephone_uri_prefix",
            F.TELEPHONE_URI,
            base,
            _all_tight,
            _start,
            _uri_body,
            lambda ctx: nearby(ctx.static, ctx.operands[-1].end, 0) == ";",
            candidate=False,
        ),
        _composition(
            "telephone_uri_context", F.TELEPHONE_URI, context, _all_tight, _local_uri, _uri_end
        ),
        _composition(
            "telephone_uri_context_prefix",
            F.TELEPHONE_URI,
            context,
            _all_tight,
            _local_uri,
            lambda ctx: nearby(ctx.static, ctx.operands[-1].end, 0) == ";",
            candidate=False,
        ),
        _composition(
            "telephone_uri_extension",
            F.TELEPHONE_URI,
            (
                uri,
                semicolon,
                _operand((_WORD,), _shape(r"(?i:ext)")),
                equals,
                _operand((_DIGIT,), _shape(r"[0-9]{1,6}")),
            ),
            _all_tight,
            _uri_extension_base,
            _uri_end,
        ),
    )


def rules():
    return (*_group_rules(), *_extension_rules(), *_uri_rules())
