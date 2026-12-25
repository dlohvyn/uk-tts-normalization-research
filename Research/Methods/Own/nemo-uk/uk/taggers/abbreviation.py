"""Graphic abbreviations; no guessing of unknown full names."""
import pynini
from .lexical_registry import weighted_registry
from .letters import alphabet_graph


def abbreviation_graph(candidates=False):
    lexical = weighted_registry("abbreviations.tsv", candidates)
    # Explicitly curated personal initials are stored in the registry.
    # Other Ukrainian initials require a recognition context, not shape alone.
    return lexical


def abbreviation_candidate_graph():
    return abbreviation_graph(candidates=True)


def initial_graph():
    """Explicit single Ukrainian initial; consumes abbreviation dot."""
    from pynini.lib import pynutil
    return (alphabet_graph("uk", 1) + pynutil.delete(".")).optimize()
