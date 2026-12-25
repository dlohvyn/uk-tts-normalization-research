from ...connectors import _all_tight
from ...primitives import _DIGIT, _SYMBOL, _WORD, _composition, _operand
from ._shared import nearby, word_char

_OPEN = {"(": ")", "[": "]"}
_CLOSE = frozenset(_OPEN.values())
_INTERNAL = ".,;!:"
_HEX = frozenset("0123456789abcdefABCDEF")
_MAX_LENGTH = 2048


def tail_atom(symbols):
    return _operand(
        (_WORD, _DIGIT, _SYMBOL),
        lambda ctx: ctx.operand.type is not _SYMBOL or ctx.surface() in symbols,
    )


def current_closers(ctx):
    left = ctx.operands[0].hypothesis
    return left.attributes.get("closers", "") if left else ""


def next_closers(ctx):
    closers = current_closers(ctx)
    symbol = ctx.surface(-1)
    if symbol in _OPEN:
        return closers + _OPEN[symbol]
    if symbol in _CLOSE:
        return closers[:-1]
    return closers


def can_append(static, edge, closers, symbols, *, escapes):
    char = nearby(static, edge, 0)
    if not char:
        return False
    if char in _CLOSE:
        return closers.endswith(char)
    if char in _OPEN:
        return len(closers) < 8
    if char == "%" and escapes:
        return all(nearby(static, edge, offset) in _HEX for offset in (1, 2))
    if char in _INTERNAL:
        for offset in range(1, 9):
            after = nearby(static, edge, offset)
            if not after or after not in _INTERNAL:
                return (
                    word_char(after)
                    or bool(after and after in symbols)
                    or (after in _CLOSE and closers.endswith(after))
                )
        return False
    return word_char(char) or char in symbols


def tail_append_guard(symbols, *, escapes):
    def can_step(ctx):
        start = ctx.operands[0].start
        right = ctx.operands[-1]
        return right.end - start <= _MAX_LENGTH and can_append(
            ctx.static, right.start, current_closers(ctx), symbols, escapes=escapes
        )

    return can_step


def projected(name, form, pattern, complete, *guards, track_closers=False):
    """Keep one composable derivation per transition, with projection at a complete edge."""
    builder = (lambda ctx: {"closers": next_closers(ctx)}) if track_closers else None
    return (
        _composition(name, form, pattern, _all_tight, *guards, complete, builder=builder),
        _composition(
            name + "_prefix",
            form,
            pattern,
            _all_tight,
            *guards,
            lambda ctx: not complete(ctx),
            candidate=False,
            builder=builder,
        ),
    )
