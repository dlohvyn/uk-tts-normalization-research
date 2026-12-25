"""Exact connector matchers and source gap policies for catalog rules."""

from unicodedata import category

from .primitives import _literal

_HYPHEN = _literal("-")
_RANGE_DASH = _literal("-", "–")
_COLON_RANGE_DASH = _literal("-", "–", "—")
_NUMERIC_SIGN = _literal("+", "-", "−")

_DOT = _literal(".")
_COMMA = _literal(",")
_COLON = _literal(":")
_DECIMAL_SEPARATOR = _literal(".", ",")
_GROUPING_SEPARATOR = _literal(",", ".", "_", "'", "’", "ʼ")
_FRACTION_SEPARATOR = _literal("/", "⁄")
_FRACTION_SLASH = _literal("⁄")


def _tight(gap):
    return gap == ""


def _horizontal_or_tight(gap):
    return all(char == "\t" or category(char) == "Zs" for char in gap)


def _gap_at(position, predicate):
    return lambda context: predicate(context.gap(position))


def _attached_left(position):
    return _gap_at(position - 1, _tight)


def _attached_right(position):
    return _gap_at(position, _tight)


def _attached_both(position):
    return lambda context: _tight(context.gap(position - 1)) and _tight(context.gap(position))


def _all_tight(context):
    return all(_tight(context.gap(index)) for index in range(len(context.operands) - 1))


def _all_whitespace(context):
    return all(context.gap(index).isspace() for index in range(len(context.operands) - 1))


def _matching_delimiters(pairs):
    return lambda context: pairs.get(context.surface(0)) == context.surface(-1)
