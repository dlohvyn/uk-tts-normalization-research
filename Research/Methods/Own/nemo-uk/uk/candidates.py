"""Weighted cardinal candidate generation, independent of context selection."""
from dataclasses import dataclass
from functools import lru_cache

import pynini
from pynini.lib import pynutil, rewrite

from .taggers.cardinal import CASES, GENDERS, ANIMACIES, cardinal_graph

DEFAULT_FEATURES = ("nom", "m", "inanimate")


@dataclass(frozen=True)
class Candidate:
    text: str
    cost: float


def feature_combinations():
    """Enumerate feature bundles, not numeric values."""
    return tuple(
        (case, gender, animacy)
        for case in CASES
        for gender in GENDERS
        for animacy in (ANIMACIES if case == "acc" else ("inanimate",))
    )


@lru_cache(maxsize=1)
def _compiled_graph():
    branches = []
    for features in feature_combinations():
        graph = cardinal_graph(*features)
        # Experimental uniform alternative prior; not a learned probability.
        cost = 0.0 if features == DEFAULT_FEATURES else 1.0
        branches.append(pynutil.add_weight(graph, cost))
    # Do not determinize the full relation across the entire integer domain.
    return pynini.union(*branches)


def candidate_graph():
    """Return a copy of the compiled weighted relation for composition."""
    return _compiled_graph().copy()


def generate_cardinal_candidates(raw: str, max_candidates: int = 32) -> list[Candidate]:
    """Unique outputs in ascending (cost, text) order.

    Unsupported inputs return []. At most one output per feature bundle
    is available in this version, so extracting the full bounded set before
    truncation ensures stable tie handling.
    """
    if type(max_candidates) is not int or max_candidates < 1:
        raise ValueError("max_candidates must be a positive integer")
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    try:
        lattice = rewrite.rewrite_lattice(pynini.accep(pynini.escape(raw)), _compiled_graph())
    except rewrite.Error:
        return []
    unique = pynini.shortestpath(
        lattice, nshortest=len(feature_combinations()), unique=True
    )
    best = {}
    for _, spoken, weight in unique.paths().items():
        cost = float(weight)
        best[spoken] = min(best.get(spoken, float("inf")), cost)
    ordered = sorted(best.items(), key=lambda pair: (pair[1], pair[0]))
    return [Candidate(spoken, cost) for spoken, cost in ordered[:max_candidates]]
