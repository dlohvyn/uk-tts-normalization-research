import regex

from ....structural_forms import StructuralFormId as F
from ...primitives import _DIGIT, _SYMBOL, _WORD, _hypothesis, _literal, _operand
from ._shared import nearby, text_atom, word_char
from .tails import projected

_PICTOGRAPH = regex.compile(r"\p{Extended_Pictographic}")
_EMOJI_CONTINUATION = regex.compile(r"[\p{Extended_Pictographic}\p{Emoji_Modifier}\ufe0f\u200d]")


def _start(ctx):
    preceding = nearby(ctx.static, ctx.operands[0].start, -1)
    return not (word_char(preceding) or (preceding and preceding in "@#._-/:?&=%"))


def _handle_end(ctx):
    end = ctx.operands[-1].end
    char = nearby(ctx.static, end, 0)
    return not (
        word_char(char) or char == "_" or (char == "." and word_char(nearby(ctx.static, end, 1)))
    )


def _hashtag_end(ctx):
    char = nearby(ctx.static, ctx.operands[-1].end, 0)
    return not (word_char(char) or char == "_" or _EMOJI_CONTINUATION.fullmatch(char))


def _handle_atom(ctx):
    return ctx.surface() == "_" or text_atom(ctx)


def _tag_start_atom(ctx):
    return text_atom(ctx) or _PICTOGRAPH.fullmatch(ctx.surface()) is not None


def _tag_atom(ctx):
    return _handle_atom(ctx) or _EMOJI_CONTINUATION.fullmatch(ctx.surface()) is not None


def _bounded(ctx):
    return ctx.operands[-1].end - ctx.operands[0].start <= 128


def rules():
    handle = _hypothesis(F.SOCIAL_HANDLE)
    tag = _hypothesis(F.HASHTAG)
    body = _operand((_WORD, _DIGIT, _SYMBOL), _handle_atom)
    tag_atom = _operand((_WORD, _DIGIT, _SYMBOL), _tag_atom)
    return (
        *projected(
            "handle_start",
            F.SOCIAL_HANDLE,
            (_literal("@"), _operand((_WORD,), text_atom)),
            _handle_end,
            _start,
            _bounded,
        ),
        *projected("handle_extend", F.SOCIAL_HANDLE, (handle, body), _handle_end, _bounded),
        *projected(
            "handle_dot",
            F.SOCIAL_HANDLE,
            (handle, _literal("."), _operand((_WORD, _DIGIT), text_atom)),
            _handle_end,
            _bounded,
        ),
        *projected(
            "hashtag_start",
            F.HASHTAG,
            (_literal("#"), _operand((_WORD, _DIGIT, _SYMBOL), _tag_start_atom)),
            _hashtag_end,
            _start,
            _bounded,
        ),
        *projected("hashtag_extend", F.HASHTAG, (tag, tag_atom), _hashtag_end, _bounded),
    )
