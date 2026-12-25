import regex

from ...structural_forms import StructuralFormId as F
from ...structural_forms import hypothesis_has_form, structural_form_guard
from ..connectors import _all_tight
from ..primitives import _DIGIT, _SEQUENCE, _SYMBOL, _composition, _operand

_QUOTE_PAIRS = {"«": "»", "“": "”", "„": "“", '"': '"', "‘": "’", "'": "'"}

_QUOTE_GLYPHS = frozenset(_QUOTE_PAIRS) | frozenset(_QUOTE_PAIRS.values())

_LITERAL_PIECE = regex.compile(r"[\p{P}\p{S}\p{M}0-9ʼ\u200d\U000e0020-\U000e007f]")

_LITERAL_GRAPHEMES = regex.compile(r"(?:(?=[\p{P}\p{S}ʼ])\X|[0-9]\ufe0f?\u20e3)+")


def _opening_quote(text, start):
    if start == 0 or text[start - 1] not in _QUOTE_PAIRS:
        return None
    opener = text[start - 1]
    previous = text[start - 2] if start >= 2 else ""
    closer = _QUOTE_PAIRS[opener]
    if previous in _QUOTE_GLYPHS and (opener == closer or previous != closer):
        return None
    if opener == closer and (previous.isalnum() or previous == "_"):
        return None
    return opener


def _quoted_payload_end(static, start):
    text = static.source_text
    opener = _opening_quote(text, start)
    if opener is None:
        return None
    closer = _QUOTE_PAIRS[opener]
    end = None
    for index in range(start, len(text)):
        char = text[index]
        if not _LITERAL_PIECE.fullmatch(char):
            break
        if char != closer:
            continue
        following = text[index + 1 : index + 2]
        if index == start:
            if following != closer:
                break
            continue
        end = index
        # Adjacent quotation glyphs can themselves be the requested literal.
        if following not in _QUOTE_GLYPHS or (opener != closer and following == opener):
            break
    if end is None or _LITERAL_GRAPHEMES.fullmatch(text[start:end]) is None:
        return None
    if static.boundaries.crosses(start - 1, end + 1) or static.boundaries.is_blocked(
        start - 1, end + 1
    ):
        return None
    return end


def _literal_prefix(context):
    hypothesis = context.operand.hypothesis
    if hypothesis is not None:
        offset = hypothesis.attributes.get("closing_quote_offset")
        return hypothesis_has_form(hypothesis, F.QUOTED_LITERAL_PREFIX) and type(offset) is int
    return (
        _LITERAL_PIECE.fullmatch(context.surface()) is not None
        and _opening_quote(context.static.source_text, context.operand.start) is not None
    )


def _closing_quote_offset(context):
    first = context.operands[0]
    if first.hypothesis is not None:
        return first.hypothesis.attributes["closing_quote_offset"]
    return _quoted_payload_end(context.static, first.start)


def _quoted_literal_rules():
    prefix = _operand(
        (_SYMBOL, _DIGIT, _SEQUENCE),
        structural_form_guard(_literal_prefix, F.QUOTED_LITERAL_PREFIX),
    )
    piece = _operand(
        (_SYMBOL, _DIGIT), lambda ctx: _LITERAL_PIECE.fullmatch(ctx.surface()) is not None
    )

    def before_closer(context):
        closing = _closing_quote_offset(context)
        return closing is not None and context.operands[-1].end < closing

    return (
        _composition(
            "quoted_literal_prefix",
            F.QUOTED_LITERAL_PREFIX,
            (prefix, piece),
            _all_tight,
            before_closer,
            candidate=False,
            builder=lambda ctx: {"closing_quote_offset": _closing_quote_offset(ctx)},
        ),
        _composition(
            "quoted_literal_join",
            F.QUOTED_LITERAL,
            (prefix, piece),
            _all_tight,
            lambda ctx: ctx.operands[-1].end == _closing_quote_offset(ctx),
        ),
    )


def rules():
    return _quoted_literal_rules()
