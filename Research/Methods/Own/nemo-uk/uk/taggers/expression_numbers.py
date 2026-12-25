"""Feature-conditioned number relations shared by the experimental expression grammars."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil, rewrite

from ..graph_utils import DIGIT, HORIZONTAL
from .cardinal import (NONZERO, agreement_domains, integer_format_graph,
                       unsigned_integer_graph)
from .decimal import _denominators, decimal_graph
from .ordinal import ordinal_graph
from .quantity import SPACE


@lru_cache(maxsize=24)
def canonical_integer(case="nom", gender="m"):
    return unsigned_integer_graph(case, gender)


@lru_cache(maxsize=24)
def integer(case="nom", gender="m"):
    return pynini.compose(integer_format_graph(), canonical_integer(case, gender)).optimize()


@lru_cache(maxsize=48)
def agreed_integer(case, gender, agreement):
    domain = agreement_domains()[("one", "few", "many").index(agreement)]
    return pynini.compose(integer_format_graph(),
                         pynini.compose(domain, canonical_integer(case, gender))).optimize()


@lru_cache(maxsize=6)
def decimal(case="nom"):
    if case == "nom":
        return decimal_graph(conjunction=False)
    if case not in ("acc", "gen", "dat", "ins", "loc"):
        raise ValueError("Unsupported decimal case")
    one, few, many = agreement_domains()
    padded = (pynini.closure(pynutil.delete("0")) + NONZERO + pynini.closure(DIGIT) |
              pynini.closure(pynutil.delete("0"), 1) + pynutil.insert("0")).optimize()
    canon = canonical_integer(case, "f")
    whole = []
    endings = {
        "acc": (" цілу", " цілих"),
        "gen": (" цілої", " цілих"),
        "dat": (" цілій", " цілим"),
        "ins": (" цілою", " цілими"),
        "loc": (" цілій", " цілих"),
    }[case]
    for domain, suffix in ((one, endings[0]), ((few | many).optimize(), endings[1])):
        whole.append(pynini.compose(integer_format_graph(), pynini.compose(domain, canon))
                     + pynutil.insert(suffix))
    tails = []
    for width, (singular, plural) in sorted(_denominators().items()):
        singular, plural = {
            "acc": (singular[:-1] + "у", plural),
            "gen": (singular[:-1] + "ої", plural),
            "dat": (singular[:-1] + "ій", plural[:-2] + "им"),
            "ins": (singular[:-1] + "ою", plural[:-2] + "ими"),
            "loc": (singular[:-1] + "ій", plural),
        }[case]
        width_domain = pynini.closure(DIGIT, width, width)
        for domain, noun in ((one, singular), ((few | many).optimize(), plural)):
            numerator = pynini.compose(padded, pynini.compose(domain, canon))
            numerator = pynini.compose(width_domain, numerator)
            tails.append(numerator + pynutil.insert(" " + noun))
    return ((pynini.union(*whole) + pynutil.delete(",") + SPACE +
             pynini.union(*tails))).optimize()


@lru_cache(maxsize=6)
def unsigned_number(case="nom", gender="m"):
    return (integer(case, gender) | decimal(case)).optimize()


@lru_cache(maxsize=6)
def sign():
    return ((pynini.cross("+", "плюс") |
             pynini.cross("-", "мінус") | pynini.cross("−", "мінус")) + SPACE).optimize()


@lru_cache(maxsize=18)
def signed_number(case="nom", gender="m"):
    return (pynini.closure(sign(), 0, 1) + unsigned_number(case, gender)).optimize()


@lru_cache(maxsize=6)
def proper_fraction(case="nom"):
    """Bounded proper fractions, retaining the numerator and denominator."""
    if case not in ("nom", "acc", "gen", "dat", "ins", "loc"):
        raise ValueError("Unsupported fraction case")
    branches = []
    one = agreement_domains()[0]
    nonone = (agreement_domains()[1] | agreement_domains()[2]).optimize()
    for denominator in (*range(2, 21), 25, 50, 100):
        domain = pynini.union(*(str(n) for n in range(1, denominator))).optimize()
        for agreement, form in ((one, "f_" + case), (nonone, "pl_" + case)):
            # Plural nominative/accusative fractions use genitive ordinals.
            if form in ("pl_nom", "pl_acc"):
                form = "pl_gen"
            try:
                noun = rewrite.one_top_rewrite(str(denominator), ordinal_graph(form))
            except (ValueError, rewrite.Error):
                continue
            numerator = pynini.compose(domain, pynini.compose(
                agreement, canonical_integer(case, "f")))
            branches.append(numerator + pynutil.delete("/" + str(denominator)) + SPACE + pynutil.insert(noun))
    return pynini.union(*branches).optimize()
