from ....structural_forms import StructuralFormId as F
from ....structural_forms import has_structural_form, structural_form_guard
from ...connectors import _DOT, _HYPHEN, _all_tight, _attached_both
from ...primitives import _SEQUENCE, _WORD, _composition, _operand
from ._shared import _LETTERS, _TEXT_ATOM, end_of_run, nearby, text_atom, word_char

# Standalone names need more evidence than hosts introduced by @ or a scheme.
_BARE_SUFFIXES = frozenset(
    [
        "app",
        "biz",
        "co",
        "com",
        "de",
        "dev",
        "edu",
        "eu",
        "example",
        "gov",
        "info",
        "io",
        "me",
        "net",
        "org",
        "pl",
        "ua",
        "uk",
        "xyz",
    ]
)


def _tld(ctx):
    text = ctx.surface()
    return 2 <= len(text) <= 63 and _LETTERS.fullmatch(text) is not None


def _tld_or_host(ctx):
    return has_structural_form(ctx, F.DOMAIN_HOST) if ctx.operand.hypothesis else _tld(ctx)


def _fits_label(ctx):
    end = ctx.operands[-1].end
    return (
        end - ctx.operands[0].start <= 63
        and nearby(ctx.static, end, 0) == "."
        and word_char(nearby(ctx.static, end, 1))
    )


def _host_end(ctx):
    end = ctx.operands[-1].end
    return end - ctx.operands[0].start <= 253 and end_of_run(ctx.static, end, "-_", ".")


def _bare_domain(ctx):
    start = ctx.operands[0].start
    previous = nearby(ctx.static, start, -1)
    return (
        not word_char(previous)
        and previous not in ("@", "-", "_", ".")
        and not (previous == "/" and nearby(ctx.static, start, -2) == "/")
        and ctx.surface(2).rsplit(".", 1)[-1].casefold() in _BARE_SUFFIXES
    )


DOMAIN_LABEL = _operand(
    (*_TEXT_ATOM.types, _SEQUENCE),
    structural_form_guard(
        lambda ctx: (
            has_structural_form(ctx, F.DOMAIN_LABEL)
            if ctx.operand.hypothesis
            else len(ctx.surface()) <= 63 and text_atom(ctx)
        ),
        F.DOMAIN_LABEL,
    ),
)


DOMAIN_TAIL = _operand((_WORD, _SEQUENCE), structural_form_guard(_tld_or_host, F.DOMAIN_HOST))


def rules():
    return (
        _composition(
            "domain_label_join",
            F.DOMAIN_LABEL,
            (_TEXT_ATOM, DOMAIN_LABEL),
            _all_tight,
            _fits_label,
            candidate=False,
        ),
        _composition(
            "domain_label_hyphen",
            F.DOMAIN_LABEL,
            (_TEXT_ATOM, _HYPHEN, DOMAIN_LABEL),
            _attached_both(1),
            _fits_label,
            candidate=False,
        ),
        _composition(
            "domain_label_double_hyphen",
            F.DOMAIN_LABEL,
            (_TEXT_ATOM, _HYPHEN, _HYPHEN, DOMAIN_LABEL),
            _all_tight,
            _fits_label,
            candidate=False,
        ),
        _composition(
            "domain_host",
            F.DOMAIN_HOST,
            (DOMAIN_LABEL, _DOT, DOMAIN_TAIL),
            _attached_both(1),
            _host_end,
            candidate=False,
        ),
        _composition(
            "domain_name",
            F.DOMAIN_NAME,
            (DOMAIN_LABEL, _DOT, DOMAIN_TAIL),
            _attached_both(1),
            _host_end,
            _bare_domain,
        ),
    )
