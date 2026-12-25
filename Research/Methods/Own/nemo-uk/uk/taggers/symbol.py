"""Meaningful standalone symbols. Punctuation is not a general symbol rule."""
from .lexical_registry import weighted_registry


def symbol_graph(candidates=False):
    return weighted_registry("symbols.tsv", candidates)


def symbol_candidate_graph():
    return symbol_graph(candidates=True)
