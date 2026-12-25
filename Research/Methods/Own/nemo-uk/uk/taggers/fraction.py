"""Simple fractions with shared ordinal denominator morphology."""
import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT
from .cardinal import (NONZERO, agreement_domains, lexicon,
                       unsigned_integer_graph)
from .ordinal import ordinal_graph

# Canonical, ungrouped numerator, 0..999999999999.
NUMERATOR = (pynini.accep("0") | NONZERO + pynini.closure(DIGIT, 0, 11)).optimize()
SLASH = pynini.union("/", "⁄")
VULGAR = pynini.string_map([
    ("½", "1/2"), ("⅓", "1/3"), ("⅔", "2/3"), ("¼", "1/4"),
    ("¾", "3/4"), ("⅕", "1/5"), ("⅖", "2/5"), ("⅗", "3/5"),
    ("⅘", "4/5"), ("⅙", "1/6"), ("⅚", "5/6"), ("⅐", "1/7"),
    ("⅛", "1/8"), ("⅜", "3/8"), ("⅝", "5/8"), ("⅞", "7/8"),
    ("⅑", "1/9"), ("⅒", "1/10"),
]).optimize()


def fraction_graph():
    """Signed simple fraction; denominator 2..9999, nominative reading."""
    cardinal = pynini.compose(NUMERATOR, unsigned_integer_graph(gender="f"))
    one, few, many = agreement_domains()
    nonone = (few | many).optimize()
    denominator = (NONZERO + pynini.closure(DIGIT, 0, 3)) - pynini.accep("1")
    singular = pynini.compose(denominator, ordinal_graph("f_nom"))
    plural = pynini.compose(denominator, ordinal_graph("pl_gen"))
    # The denominator agrees with the numerator's terminal cardinal component.
    fraction = (pynini.compose(one, cardinal) + pynutil.delete(SLASH)
                + pynutil.insert(" ") + singular |
                pynini.compose(nonone, cardinal) + pynutil.delete(SLASH)
                + pynutil.insert(" ") + plural).optimize()
    sign = pynini.closure(lexicon("signs") + pynutil.insert(" "), 0, 1)
    return (sign + (fraction | pynini.compose(VULGAR, fraction))).optimize()
