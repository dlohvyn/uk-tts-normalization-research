"""Ukrainian comma-decimal grammar with precision-preserving readings."""
import csv

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, ROOT
from .cardinal import (NONZERO, agreement_domains, integer_format_graph,
                       lexicon, unsigned_integer_graph)
from .digit import digit_graph

MAX_PRECISION = 6


def _denominators():
    path = ROOT / "data" / "numbers" / "decimal_denominators.tsv"
    with path.open(encoding="utf-8", newline="") as stream:
        forms = {int(n): (singular, plural)
                 for n, singular, plural in csv.reader(stream, delimiter="\t")}
    if set(forms) != set(range(1, MAX_PRECISION + 1)):
        raise ValueError("Incomplete decimal denominator resource")
    return forms


def _sign():
    return pynini.closure(lexicon("signs") + pynutil.insert(" "), 0, 1)


def decimal_graph(*, conjunction=True):
    """Formal default: whole and fractional components, nominative feminine."""
    cardinal = unsigned_integer_graph(gender="f")
    one, few, many = agreement_domains()
    nonone = (few | many).optimize()
    whole = pynini.union(
        pynini.compose(integer_format_graph(), pynini.compose(one, cardinal))
        + pynutil.insert(" ціла й " if conjunction else " ціла "),
        pynini.compose(integer_format_graph(), pynini.compose(nonone, cardinal))
        + pynutil.insert(" цілих і " if conjunction else " цілих "),
    ).optimize()

    # Fraction width determines denominator; zeros do not change that width.
    # Remove only leading zeros for numeric numerator interpretation.
    padded = (pynini.closure(pynutil.delete("0")) + NONZERO
              + pynini.closure(DIGIT)
              | pynini.closure(pynutil.delete("0"), 1) + pynutil.insert("0"))
    numerator = pynini.compose(padded, cardinal)
    alternatives = []
    for width, (singular, plural) in sorted(_denominators().items()):
        length = pynini.closure(DIGIT, width, width)
        for agreement, noun in ((one, singular), (nonone, plural)):
            domain = pynini.intersect(length, agreement).optimize()
            alternatives.append(pynini.compose(domain, numerator)
                                + pynutil.insert(" " + noun))
    fraction = pynini.union(*alternatives).optimize()
    return (_sign() + whole + pynutil.delete(",") + fraction).optimize()


def decimal_comma_graph():
    """Alternative reading: masculine integer, 'кома', fractional digits."""
    whole = pynini.compose(integer_format_graph(), unsigned_integer_graph())
    return (_sign() + whole + pynini.cross(",", " кома ")
            + digit_graph(MAX_PRECISION)).optimize()


def decimal_candidate_graph():
    return (decimal_graph() |
            pynutil.add_weight(decimal_comma_graph(), 1.0)).optimize()
