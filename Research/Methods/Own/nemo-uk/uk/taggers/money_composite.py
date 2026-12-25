"""Structure-preserving fractional and explicit major/minor MONEY amounts."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, HORIZONTAL
from .money import currency_rows
from .money_units import strict_aliases, minor_aliases
from .money_policy import _strict_forms
from .quantity import (SPACE, SIGN_WORD, DELETE_GAP, alias_acceptor,
                       unsigned_quantity_graph, minor_to_canonical_graph)
from .scales import unsigned_fraction


def _marker(aliases):
    return pynutil.delete(alias_acceptor(aliases))


@lru_cache(maxsize=1)
def _build():
    fraction = SIGN_WORD + unsigned_fraction()
    suffixes, branches = [], []
    for row in currency_rows():
        major_forms, minor_forms = _strict_forms(row)
        suffix = strict_aliases(row, "suffix")
        prefix = strict_aliases(row, "prefix")
        if suffix:
            suffixes.append(DELETE_GAP + _marker(suffix) + SPACE +
                            pynutil.insert(major_forms.fractional))
        if prefix:
            branches.append(_marker(prefix) + DELETE_GAP + fraction +
                            SPACE + pynutil.insert(major_forms.fractional))

        minor_markers = minor_aliases(row)
        if not minor_markers:
            continue
        minor = unsigned_quantity_graph(minor_forms)
        minor_suffix = DELETE_GAP + _marker(minor_markers)
        # Minor-only quantities are ordinary cardinal amounts.
        branches.append(SIGN_WORD + minor + minor_suffix)

        # Explicit compatible UAH pair: minor magnitude 0..99.
        # Two-digit padding (00..09) is permitted for this component only.
        one_digit = pynini.compose(DIGIT, minor)
        two_digits = pynini.closure(DIGIT, 2, 2)
        padded = pynini.compose(two_digits, pynini.compose(minor_to_canonical_graph(), minor))
        bounded_minor = (one_digit | padded).optimize()
        major = unsigned_quantity_graph(major_forms)
        separator = pynini.cross(HORIZONTAL, " ")
        branches.append(SIGN_WORD + major + DELETE_GAP + _marker(suffix) +
                        separator + bounded_minor + minor_suffix)
    if suffixes:
        # Factor the shared fraction grammar ahead of the currency lexicon.
        branches.append(fraction + pynini.union(*suffixes).optimize())
    return pynini.union(*branches).optimize()


def money_composite_graph():
    """No fraction reduction, rounding, carry or automatic decomposition."""
    return _build().copy()
