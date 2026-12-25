"""Digit-by-digit reading, separate from cardinal interpretation."""
import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT
from .cardinal import lexicon

MAX_DIGITS = 32


def digit_graph(max_digits=MAX_DIGITS):
    """Read every digit; no sign, punctuation or internal whitespace."""
    if type(max_digits) is not int or not 1 <= max_digits <= MAX_DIGITS:
        raise ValueError("Invalid digit limit")
    atom = (lexicon("zero") | lexicon("digits")).optimize()
    # Avoid the unbounded-closure sentinel when exactly one digit is allowed.
    if max_digits == 1:
        return atom
    return (atom + pynini.closure(pynutil.insert(" ") + atom,
                                  0, max_digits - 1)).optimize()


def leading_zero_graph():
    """Automatic DIGIT policy: 2..32 digits beginning with zero."""
    domain = "0" + pynini.closure(DIGIT, 1, MAX_DIGITS - 1)
    return pynini.compose(domain, digit_graph()).optimize()
