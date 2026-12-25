"""Shared finite-state temporal field domains and padded numerals."""
import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT
from .cardinal import unsigned_integer_graph


def two_digit_domain(low, high):
    """Finite calendar/clock field, not an enumeration of dates or times."""
    if not 0 <= low <= high <= 99:
        raise ValueError("Invalid two-digit range")
    return pynini.union(*(f"{n:02d}" for n in range(low, high + 1))).optimize()


def unpad_two():
    return (pynutil.delete("0") + DIGIT |
            pynini.union(*"123456789") + DIGIT).optimize()


def two_digit_number(low, high, graph, allow_single=False):
    padded = pynini.compose(two_digit_domain(low, high), unpad_two())
    if allow_single and low <= 9:
        single = pynini.union(*(str(n) for n in range(low, min(high, 9) + 1)))
        padded = padded | single
    return pynini.compose(padded, graph).optimize()


def bounded_quantity(low, high, forms):
    from .quantity import unsigned_quantity_graph
    return two_digit_number(low, high, unsigned_quantity_graph(forms))
