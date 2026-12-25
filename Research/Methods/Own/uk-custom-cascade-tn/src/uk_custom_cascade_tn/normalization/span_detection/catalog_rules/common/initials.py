import regex

from ...structural_forms import StructuralFormId as F
from ...structural_forms import has_structural_form, structural_form_guard
from ..connectors import _DOT, _attached_left, _gap_at, _horizontal_or_tight
from ..primitives import _SEQUENCE, _WORD, _composition, _hypothesis, _operand

_INITIAL_LETTER = regex.compile(r"\p{Lu}\p{M}*")


def _initial_letter(context):
    end = context.operand.end
    return (
        _INITIAL_LETTER.fullmatch(context.surface()) is not None
        and context.static.source_text[end : end + 1] == "."
    )


def _initial_at(static, index):
    if not 0 <= index < len(static.tokens) - 1:
        return None
    letter, dot = static.tokens[index : index + 2]
    text = static.source_text
    if (
        letter.type is _WORD
        and letter.end == dot.start
        and text[dot.start : dot.end] == "."
        and _INITIAL_LETTER.fullmatch(text[letter.start : letter.end]) is not None
    ):
        return letter.start, dot.end
    return None


def _same_initial_run(static, left, right):
    start, end = left[0], right[1]
    return (
        not static.boundaries.crosses(start, end)
        and not static.boundaries.is_blocked(start, end)
        and _horizontal_or_tight(static.source_text[left[1] : right[0]])
    )


def _initial_run_start(context):
    operand = context.operand
    if operand.hypothesis is None:
        return False
    if has_structural_form(context, F.INITIALS_PREFIX):
        return True
    if not has_structural_form(context, F.DOTTED_INITIAL):
        return False
    previous = _initial_at(context.static, operand.token_start - 2)
    return previous is None or not _same_initial_run(
        context.static, previous, (operand.start, operand.end)
    )


def _initial_run_continues(context):
    last = context.operands[-1]
    following = _initial_at(context.static, last.token_end)
    return following is not None and _same_initial_run(
        context.static, (last.start, last.end), following
    )


def _initials_rules(letter):
    pattern = (
        _operand(
            (_SEQUENCE,),
            structural_form_guard(_initial_run_start, F.INITIALS_PREFIX, F.DOTTED_INITIAL),
        ),
        _hypothesis(F.DOTTED_INITIAL),
    )

    adjacent = _gap_at(0, _horizontal_or_tight)

    return (
        _composition(
            "initials_part", F.DOTTED_INITIAL, (letter, _DOT), _attached_left(1), candidate=False
        ),
        _composition(
            "initials_prefix",
            F.INITIALS_PREFIX,
            pattern,
            adjacent,
            _initial_run_continues,
            candidate=False,
        ),
        _composition(
            "initials_join",
            F.INITIALS,
            pattern,
            adjacent,
            lambda ctx: not _initial_run_continues(ctx),
        ),
    )


def rules():
    return _initials_rules(_operand((_WORD,), _initial_letter))
