"""Explicit DIGIT reading strategies, independent of automatic classification."""
from functools import lru_cache
from enum import Enum

import pynini
from pynini.lib import pynutil, rewrite

from ..graph_utils import DIGIT, HORIZONTAL
from .cardinal import NONZERO, unsigned_integer_graph, lexicon
from .digit import digit_graph, MAX_DIGITS


class GroupingStrategy(str, Enum):
    PRESERVE_INPUT = "PRESERVE_INPUT"
    FIXED_SIZE = "FIXED_SIZE"
    CUSTOM = "CUSTOM"


class GroupingDirection(str, Enum):
    LEFT_TO_RIGHT = "LEFT_TO_RIGHT"
    RIGHT_TO_LEFT = "RIGHT_TO_LEFT"


def _exact(graph, length):
    return pynini.compose(pynini.closure(DIGIT, length, length), graph).optimize()


@lru_cache(maxsize=1)
def _flatten():
    # Strip only accepted internal horizontal separators, with no empty groups.
    # Output projection retains the original digit sequence.
    gap = pynini.closure(pynutil.delete(HORIZONTAL), 0, 1)
    return (DIGIT + pynini.closure(gap + DIGIT, 0, MAX_DIGITS - 1)).optimize()


@lru_cache(maxsize=1)
def _group():
    zero = lexicon("zero")
    zeros = digit_graph(3)
    zeros = pynini.compose(pynini.closure("0", 1, 3), zeros)
    cardinal = pynini.compose(NONZERO + pynini.closure(DIGIT, 0, 2),
                             unsigned_integer_graph())
    leading = zero + pynutil.insert(" ")
    result = zeros | cardinal | leading + cardinal | leading + leading + cardinal
    return pynini.compose(pynini.closure(DIGIT, 1, 3), result).optimize()


def _join(graphs, separator):
    result = graphs[0]
    for graph in graphs[1:]:
        result = result + separator + graph
    return result


@lru_cache(maxsize=1)
def _by_digit():
    return pynini.compose(_flatten(), digit_graph()).optimize()


def grouped_digit_graph(strategy, *, group_size=None, direction=GroupingDirection.LEFT_TO_RIGHT,
                        custom_groups=None):
    """Compile a deterministic explicit reading relation.

    custom_groups are positive lengths (1..3), not numeric values.
    All strategies preserve every digit and total order; no automatic class
    assignment is performed. Input length is bounded at MAX_DIGITS.
    """
    strategy = GroupingStrategy(strategy)
    direction = GroupingDirection(direction)
    group = _group()
    space = pynutil.insert(" ")
    if strategy is GroupingStrategy.PRESERVE_INPUT:
        if group_size is not None or custom_groups is not None or direction is not GroupingDirection.LEFT_TO_RIGHT:
            raise ValueError("PRESERVE_INPUT takes no grouping parameters")
        sep = pynini.cross(HORIZONTAL, " ")
        relation = group + pynini.closure(sep + group, 0, MAX_DIGITS - 1)
        # Restrict TOTAL digits, not the number of groups, by the flatten domain.
        domain = pynini.project(_flatten().copy(), "input").optimize()
        return pynini.compose(domain, relation).optimize()
    if strategy is GroupingStrategy.CUSTOM:
        if group_size is not None or direction is not GroupingDirection.LEFT_TO_RIGHT:
            raise ValueError("CUSTOM takes only explicit group lengths")
        if not isinstance(custom_groups, (list, tuple)) or not custom_groups or any(
                type(n) is not int or not 1 <= n <= 3 for n in custom_groups):
            raise ValueError("CUSTOM requires group lengths in 1..3")
        if sum(custom_groups) > MAX_DIGITS:
            raise ValueError("Sequence too long")
        partition = _join([_exact(group, n) for n in custom_groups], space)
        return pynini.compose(_flatten(), partition).optimize()
    if custom_groups is not None or type(group_size) is not int or not 1 <= group_size <= 3:
        raise ValueError("FIXED_SIZE requires group_size in 1..3")
    exact = {n: _exact(group, n) for n in range(1, group_size + 1)}
    alternatives = []
    for length in range(1, MAX_DIGITS + 1):
        quotient, remainder = divmod(length, group_size)
        widths = [group_size] * quotient
        if remainder:
            if direction is GroupingDirection.LEFT_TO_RIGHT:
                widths.append(remainder)
            else:
                widths.insert(0, remainder)
        alternatives.append(_join([exact[n] for n in widths], space))
    return pynini.compose(_flatten(), pynini.union(*alternatives)).optimize()


def digit_sequence_graph():
    """DIGIT_BY_DIGIT over contiguous or horizontally grouped input."""
    return _by_digit().copy()


def read_digit_sequence(raw, *, strategy=None, group_size=None,
                        direction=GroupingDirection.LEFT_TO_RIGHT, custom_groups=None):
    """Explicit class/reading request; does not perform detection."""
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    if strategy is None:
        if group_size is not None or custom_groups is not None or GroupingDirection(direction) is not GroupingDirection.LEFT_TO_RIGHT:
            raise ValueError("Grouping parameters require an explicit strategy")
        graph = digit_sequence_graph()
    else:
        graph = grouped_digit_graph(strategy, group_size=group_size,
                                    direction=direction, custom_groups=custom_groups)
    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)), graph)
