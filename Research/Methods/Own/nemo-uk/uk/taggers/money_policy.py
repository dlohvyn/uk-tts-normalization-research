"""Policy-aware MONEY WFSTs; the existing money.py is the legacy baseline."""
from dataclasses import replace
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, SIGN
from ..reading_policy import (
    ReadingProfile, resolve_profile, permits, MONEY_UNITS, MONEY_FRACTIONAL,
    MONEY_SIMPLIFIED,
)
from .cardinal import integer_format_graph
from .decimal import decimal_graph, MAX_PRECISION
from .money import currency_rows, money_graph
from .money_units import strict_aliases
from .quantity import (SPACE, SIGN_WORD, DELETE_GAP, alias_acceptor,
                       minor_to_canonical_graph, noun_forms, unsigned_quantity_graph)

# The currently supported currencies all have two conventional minor digits.
# Other minor precisions require extending the currency registry contract.
INTEGER = pynini.project(integer_format_graph(), "input").optimize()
SIGNED_INTEGER = pynini.closure(SIGN, 0, 1) + INTEGER
TWO = pynini.closure(DIGIT, 2, 2)
OTHER = (DIGIT | pynini.closure(DIGIT, 3, MAX_PRECISION)).optimize()
COMMA = pynutil.delete(",")


def _restrict_decimal(graph, fraction_domain):
    return pynini.compose(SIGNED_INTEGER + "," + fraction_domain, graph)


def _strict_forms(row):
    major = noun_forms(row, "major_")
    if row["id"] == "USD":
        # An explicit USD code identifies US dollars. Do not assume bare '$'.
        major = replace(major, one="долар США", few="долари США",
                        many="доларів США", fractional="долара США")
    elif row["id"] == "EUR":
        major = replace(major, gender="m")
    return major, noun_forms(row, "minor_")


def _amount(row, profile, candidates, formal):
    major_forms, minor_forms = _strict_forms(row)
    major = unsigned_quantity_graph(major_forms)
    minor = unsigned_quantity_graph(minor_forms)
    two_minor = pynini.compose(TWO, pynini.compose(minor_to_canonical_graph(), minor))
    monetary = SIGN_WORD + major + pynini.closure(COMMA + SPACE + two_minor, 0, 1)
    fraction = formal + SPACE + pynutil.insert(major_forms.fractional)
    branches = []
    if permits(profile, MONEY_UNITS):
        branches.append(monetary)
    if permits(profile, MONEY_FRACTIONAL):
        branches.append(_restrict_decimal(fraction, OTHER))
        if candidates:
            # A structure-preserving fractional alternative for conventional precision.
            branches.append(pynutil.add_weight(_restrict_decimal(fraction, TWO), 1.0))

    if candidates and permits(profile, MONEY_SIMPLIFIED):
        # Exactly equivalent minor quantities only: 1 digit is padded, >2
        # digits are eligible only if all digits beyond the second are zero.
        extra_precision = pynini.closure(pynutil.delete("0"), 1, MAX_PRECISION - 2)
        exact_two = (DIGIT + pynutil.insert("0") |
                     DIGIT + DIGIT + extra_precision).optimize()
        exact_minor = pynini.compose(exact_two, two_minor)
        branches.append(pynutil.add_weight(SIGN_WORD + major + COMMA + SPACE +
                                           exact_minor, 1.0))
        # Optional omission of an explicitly zero minor component.
        branches.append(pynutil.add_weight(SIGN_WORD + major + pynutil.delete(",00"), 1.0))
        # Optional omission of zero major component if minor value is nonzero.
        nonzero_minor = pynini.compose((TWO - pynini.accep("00")).optimize(), two_minor)
        branches.append(pynutil.add_weight(SIGN_WORD + pynutil.delete("0,") +
                                           nonzero_minor, 1.0))
    return pynini.union(*branches).optimize()


@lru_cache(maxsize=3)
def _build(profile, candidates):
    formal = decimal_graph(conjunction=False)
    graphs = []
    for row in currency_rows():
        amount = _amount(row, profile, candidates, formal)
        for position in ("prefix", "suffix"):
            aliases = strict_aliases(row, position)
            if not aliases:
                continue
            marker = pynutil.delete(alias_acceptor(aliases))
            graphs.append(marker + DELETE_GAP + amount if position == "prefix"
                          else amount + DELETE_GAP + marker)
    return pynini.union(*graphs).optimize()


def money_policy_graph(profile=ReadingProfile.STRICT, candidates=False):
    profile = resolve_profile(profile)
    if profile is ReadingProfile.LEGACY:
        return money_graph()
    # Deterministic strict and simplify share the same primary reading.
    if not candidates or profile is ReadingProfile.EXPAND:
        profile = ReadingProfile.STRICT
    return _build(profile, candidates).copy()
