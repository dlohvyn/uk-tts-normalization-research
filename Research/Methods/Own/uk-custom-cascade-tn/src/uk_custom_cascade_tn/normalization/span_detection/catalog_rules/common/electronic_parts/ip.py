from ipaddress import IPv6Address

from ....structural_forms import StructuralFormId as F
from ....structural_forms import has_structural_form, structural_form_guard
from ...connectors import _COLON, _DOT, _all_tight, _attached_both
from ...primitives import (
    _DIGIT,
    _SEQUENCE,
    _WORD,
    _composition,
    _hypothesis,
    _literal,
    _operand,
    _shape,
)
from ._shared import end_of_run, nearby, word_char
from .email import LOCAL_PART, email_start


def _surface(ctx):
    return ctx.static.source_text[ctx.operands[0].start : ctx.operands[-1].end]


def _ip_edges(ctx, extra=""):
    previous = nearby(ctx.static, ctx.operands[0].start, -1)
    return (
        not word_char(previous)
        and not (previous and previous in "._-" + extra)
        and end_of_run(ctx.static, ctx.operands[-1].end, "_-", "." + extra)
    )


def _ipv4(ctx):
    fields = _surface(ctx).split(".")
    return (
        _ip_edges(ctx)
        and len(fields) == 4
        and all(
            1 <= len(field) <= 3 and field.isascii() and field.isdecimal() and int(field) <= 255
            for field in fields
        )
    )


def _ipv6_prefix(ctx):
    text = _surface(ctx)
    return len(text) <= 45 and text.count(":") <= 8 and text.count("::") <= 1 and ":::" not in text


def _ipv6(ctx):
    if not _ipv6_prefix(ctx) or not _ip_edges(ctx, ":"):
        return False
    try:
        IPv6Address(_surface(ctx))
    except ValueError:
        return False
    return True


def _after_compression(ctx):
    return ctx.surface(0).endswith("::")


def _not_after_compression(ctx):
    return not ctx.surface(0).endswith(":")


PORT = _operand((_DIGIT,), _shape(r"[0-9]{1,5}"), lambda ctx: int(ctx.surface()) <= 65535)


def _ipv6_rules():
    hex_atom = _operand((_DIGIT, _WORD), _shape(r"[0-9A-Fa-f]{1,4}"))
    hextet = _operand(
        (_DIGIT, _WORD, _SEQUENCE),
        structural_form_guard(
            lambda ctx: (
                has_structural_form(ctx, F.HEX_FIELD) if ctx.operand.hypothesis else _shape_hex(ctx)
            ),
            F.HEX_FIELD,
        ),
    )
    prefix = _hypothesis(F.IPV6_SEQUENCE)
    piece = _operand(
        hextet.types,
        structural_form_guard(
            lambda ctx: (
                has_structural_form(ctx, F.HEX_FIELD, F.IPV4)
                if ctx.operand.hypothesis
                else _shape_hex(ctx)
            ),
            F.HEX_FIELD,
            F.IPV4,
        ),
    )
    patterns = (
        ("compression", (_COLON, _COLON), ()),
        ("compress_field", (hextet, _COLON, _COLON), ()),
        ("extend", (prefix, _COLON, piece), (_not_after_compression,)),
        ("compress", (prefix, _COLON, _COLON), (_not_after_compression,)),
        ("after_compression", (prefix, piece), (_after_compression,)),
    )
    return (
        _composition(
            "ip_hex_field",
            F.HEX_FIELD,
            (hextet, hex_atom),
            _all_tight,
            lambda ctx: len(_surface(ctx)) <= 4,
            candidate=False,
        ),
        _composition(
            "ipv6_pair_prefix",
            F.IPV6_SEQUENCE,
            (hextet, _COLON, piece),
            _all_tight,
            _ipv6_prefix,
            candidate=False,
        ),
        *(
            rule
            for name, pattern, guards in patterns
            for rule in (
                _composition(
                    f"ipv6_{name}_prefix",
                    F.IPV6_SEQUENCE,
                    pattern,
                    _all_tight,
                    *guards,
                    _ipv6_prefix,
                    candidate=False,
                ),
                _composition(f"ipv6_{name}", F.IPV6, pattern, _all_tight, *guards, _ipv6),
            )
        ),
    )


_shape_hex = _shape(r"[0-9A-Fa-f]{1,4}")


def _prefix_length(ctx):
    limit = 32 if ctx.operands[0].hypothesis.attributes["form"] == F.IPV4 else 128
    return int(ctx.surface(2)) <= limit


def rules():
    pair = _hypothesis(F.DOT_PAIR)
    address = _hypothesis(F.IPV4, F.IPV6)
    brackets = _hypothesis(F.IP_BRACKETED)
    return (
        _composition("ipv4", F.IPV4, (pair, _DOT, pair), _attached_both(1), _ipv4),
        *_ipv6_rules(),
        _composition(
            "ip_bracketed",
            F.IP_BRACKETED,
            (_literal("["), address, _literal("]")),
            _all_tight,
            candidate=False,
        ),
        _composition(
            "ip_port",
            F.IP_ENDPOINT,
            (_hypothesis(F.IPV4, F.IP_BRACKETED), _COLON, PORT),
            _attached_both(1),
        ),
        _composition(
            "ip_prefix_length",
            F.IP_PREFIX,
            (address, _literal("/"), _operand((_DIGIT,), _shape(r"[0-9]{1,3}"))),
            _attached_both(1),
            _prefix_length,
        ),
        _composition(
            "email_ip_literal",
            F.EMAIL,
            (LOCAL_PART, _literal("@"), brackets),
            _attached_both(1),
            email_start,
        ),
    )
