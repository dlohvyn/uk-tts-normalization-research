import unicodedata

import regex

from ...primitives import _DIGIT, _WORD, _operand

_LETTERS = regex.compile(r"(?:\p{L}\p{M}*)+")
_WORD_OR_DIGITS = regex.compile(r"(?:\p{L}\p{M}*)+|[0-9]+")


def text_atom(ctx):
    return _WORD_OR_DIGITS.fullmatch(ctx.surface()) is not None


_TEXT_ATOM = _operand((_WORD, _DIGIT), text_atom)


def word_char(char):
    return bool(char) and (char.isalnum() or unicodedata.category(char).startswith("M"))


def nearby(static, edge, displacement):
    """Peek at an accessible source character relative to an operand edge."""
    index = edge + displacement
    if not 0 <= index < len(static.source_text):
        return ""
    start, end = (index, edge + 1) if displacement < 0 else (edge - 1, index + 1)
    if static.boundaries.crosses(start, end) or static.boundaries.is_blocked(index, index + 1):
        return ""
    return static.source_text[index]


def end_of_run(static, end, continuations, field_separators=""):
    following = nearby(static, end, 0)
    if word_char(following) or (following and following in continuations):
        return False
    if following and following in field_separators:
        after = nearby(static, end, 1)
        return not (word_char(after) or (after and after in continuations + field_separators))
    return True
