from ....structural_forms import StructuralFormId as F
from ....structural_forms import has_structural_form, structural_form_guard
from ...connectors import _DOT, _all_tight, _attached_both
from ...primitives import _SEQUENCE, _composition, _hypothesis, _literal, _operand
from ._shared import _TEXT_ATOM, nearby, text_atom, word_char
from .domains import DOMAIN_LABEL, DOMAIN_TAIL, _host_end

_LOCAL_MARKS = ".+_-%!"


def _before_at(ctx):
    return nearby(ctx.static, ctx.operand.end, 0) == "@" and text_atom(ctx)


def _ends_at_at(ctx):
    return nearby(ctx.static, ctx.operands[-1].end, 0) == "@"


def email_start(ctx):
    previous = nearby(ctx.static, ctx.operands[0].start, -1)
    return not (word_char(previous) or (previous and previous in _LOCAL_MARKS + "@"))


LOCAL_PART = _operand(
    (*_TEXT_ATOM.types, _SEQUENCE),
    structural_form_guard(
        lambda ctx: (
            has_structural_form(ctx, F.EMAIL_LOCAL_PART)
            if ctx.operand.hypothesis
            else text_atom(ctx)
        ),
        F.EMAIL_LOCAL_PART,
    ),
)


def rules():
    at = _literal("@")
    core = _hypothesis(F.EMAIL_CORE)
    return (
        _composition(
            "email_local_join",
            F.EMAIL_LOCAL_PART,
            (_TEXT_ATOM, LOCAL_PART),
            _all_tight,
            _ends_at_at,
            candidate=False,
        ),
        _composition(
            "email_local_punctuated",
            F.EMAIL_LOCAL_PART,
            (_TEXT_ATOM, _literal(*_LOCAL_MARKS), LOCAL_PART),
            _attached_both(1),
            _ends_at_at,
            candidate=False,
        ),
        _composition(
            "email_core",
            F.EMAIL_CORE,
            (LOCAL_PART, at, DOMAIN_LABEL),
            _attached_both(1),
            candidate=False,
        ),
        _composition(
            "email_local_prefix_core",
            F.EMAIL_CORE,
            (_TEXT_ATOM, _DOT, core),
            _attached_both(1),
            candidate=False,
        ),
        _composition(
            "email_domain_label",
            F.EMAIL,
            (core, _DOT, DOMAIN_TAIL),
            _attached_both(1),
            _host_end,
            email_start,
        ),
        _composition(
            "email_local_prefix_address",
            F.EMAIL,
            (_hypothesis(F.EMAIL_LOCAL_PART), at, _hypothesis(F.DOMAIN_HOST)),
            _attached_both(1),
            email_start,
        ),
    )
