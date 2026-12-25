"""Explicit alphabet spelling and conservative automatic LETTERS registry."""
from functools import lru_cache
import pynini
from pynini.lib import pynutil
from .lexical_registry import rows, mapping, weighted_registry


@lru_cache(maxsize=2)
def _alphabet(script):
    pairs = [(r["letter"], r["spoken"]) for r in rows("alphabet.tsv")
             if r["script"] == script]
    expected = {"uk": 33, "latin": 26}
    if script not in expected or len(pairs) != expected[script] or len(dict(pairs)) != len(pairs):
        raise ValueError(f"Invalid alphabet: {script}")
    return mapping(pairs)


def alphabet_graph(script="uk", max_letters=32):
    """Explicitly requested spelling; not an automatic uppercase classifier."""
    if type(max_letters) is not int or not 1 <= max_letters <= 32:
        raise ValueError("Invalid letter limit")
    atom = _alphabet(script)
    # Pynini interprets upper=0 as unbounded, not zero repetitions.
    if max_letters == 1:
        return atom.copy()
    return (atom + pynini.closure(pynutil.insert(" ") + atom,
                                  0, max_letters - 1)).optimize()


def letters_graph(candidates=False):
    return weighted_registry("initialisms.tsv", candidates)


def letters_candidate_graph():
    return letters_graph(candidates=True)
