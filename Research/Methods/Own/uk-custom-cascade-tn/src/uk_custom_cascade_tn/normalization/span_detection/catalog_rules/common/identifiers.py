import regex

from ...structural_forms import StructuralFormId as F
from ...structural_forms import is_identifier_fragment, structural_form_guard
from ..connectors import _DOT, _HYPHEN, _all_tight, _attached_both, _attached_right
from ..primitives import (
    _DIGIT,
    _DIGITS,
    _SEQUENCE,
    _SYMBOL,
    _WORD,
    _composition,
    _hypothesis,
    _literal,
    _operand,
    _shape,
)

_CODE_LABEL = regex.compile(r"(?V1)[\p{Lu}&&[\p{Latin}\p{Cyrillic}]]{1,6}")


def _touches_compact_neighbor(static, token_index, edge, *, before):
    if not 0 <= token_index < len(static.tokens):
        return False
    token = static.tokens[token_index]
    return (
        edge == (token.end if before else token.start)
        and not static.boundaries.crosses(edge - 1, edge + 1)
        and not static.boundaries.is_blocked(token.start, token.end)
        and (
            token.type is _DIGIT
            or (
                token.type is _WORD
                and _CODE_LABEL.fullmatch(static.source_text[token.start : token.end]) is not None
            )
        )
    )


def _compact_start(context):
    first = context.operands[0]
    return not _touches_compact_neighbor(
        context.static, first.token_start - 1, first.start, before=True
    )


def _compact_end(context):
    last = context.operands[-1]
    return not _touches_compact_neighbor(context.static, last.token_end, last.end, before=False)


def _alternates_fragment(context):
    left, right = context.operands
    return context.static.tokens[left.token_end - 1].type is not right.type


def _numbered_identifier_rules(code_label):
    prefix = _operand((_WORD, _SYMBOL), lambda ctx: ctx.surface() in {"N", "№"})
    numbered = _hypothesis(F.NUMBERED_IDENTIFIER)
    version_prefix = _operand((_WORD,), lambda ctx: ctx.surface() in {"v", "V"})
    return (
        _composition("numbered_identifier", F.NUMBERED_IDENTIFIER, (prefix, _DIGITS)),
        _composition(
            "numbered_identifier_extend",
            F.NUMBERED_IDENTIFIER,
            (numbered, _literal("-", "/"), _DIGITS),
            _attached_both(1),
        ),
        _composition(
            "short_model_code", F.IDENTIFIER, (code_label, _HYPHEN, _DIGITS), _attached_both(1)
        ),
        _composition(
            "version_prefix",
            F.VERSION_PREFIX,
            (version_prefix, _DIGITS),
            _attached_right(0),
            candidate=False,
        ),
        _composition(
            "dotted_version_prefix",
            F.VERSION_PREFIX,
            (version_prefix, _DOT, _DIGITS),
            _attached_both(1),
            candidate=False,
        ),
        _composition(
            "version_field",
            F.DOTTED_VERSION,
            (
                _operand(
                    (_SEQUENCE,),
                    structural_form_guard(
                        lambda context: is_identifier_fragment(
                            context, F.VERSION_PREFIX, F.DOTTED_VERSION
                        ),
                        F.VERSION_PREFIX,
                        F.DOTTED_VERSION,
                    ),
                ),
                _DOT,
                _DIGITS,
            ),
            _attached_both(1),
        ),
    )


def identifier_label():
    return _operand((_WORD,), _shape(r"[A-Z]{1,6}"))


def rules():
    ident_label = identifier_label()
    code_label = _operand((_WORD,), lambda ctx: _CODE_LABEL.fullmatch(ctx.surface()) is not None)
    digit_label = _hypothesis(F.IDENTIFIER_FRAGMENT)
    code_atom = _operand(
        (_DIGIT, _WORD),
        lambda ctx: ctx.operand.type is _DIGIT or _CODE_LABEL.fullmatch(ctx.surface()) is not None,
    )
    return (
        _composition(
            "hyphenated_identifier",
            F.IDENTIFIER,
            (code_label, _HYPHEN, _DIGITS, _HYPHEN, code_label),
            _all_tight,
        ),
        _composition(
            "hyphenated_letter_identifier",
            F.IDENTIFIER,
            (ident_label, _HYPHEN, ident_label),
            _attached_both(1),
        ),
        _composition(
            "compact_identifier",
            F.IDENTIFIER,
            (code_label, _DIGITS),
            _all_tight,
            _compact_start,
            _compact_end,
        ),
        _composition(
            "identifier_digit_label",
            F.IDENTIFIER_FRAGMENT,
            (_DIGITS, code_label),
            _all_tight,
            candidate=False,
        ),
        _composition(
            "identifier_fragment_extend",
            F.IDENTIFIER_FRAGMENT,
            (digit_label, code_atom),
            _all_tight,
            _alternates_fragment,
            candidate=False,
        ),
        _composition(
            "compact_identifier_suffix",
            F.IDENTIFIER,
            (code_label, digit_label),
            _all_tight,
            _compact_start,
            _compact_end,
        ),
        _composition(
            "connected_identifier_suffix",
            F.IDENTIFIER,
            (code_label, _literal("-", "_"), digit_label),
            _attached_both(1),
            _compact_end,
        ),
        _composition(
            "underscored_identifier",
            F.IDENTIFIER,
            (code_label, _literal("_"), _DIGITS),
            _attached_both(1),
            _compact_end,
        ),
        *_numbered_identifier_rules(code_label),
    )
