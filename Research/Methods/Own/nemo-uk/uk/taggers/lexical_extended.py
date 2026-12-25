"""Extended lexical domains; explicit modes remain distinct from detection."""
from functools import lru_cache
import pynini
from pynini.lib import pynutil, rewrite

from ..graph_utils import HORIZONTAL
from .lexical_registry import rows, mapping, weighted_registry
from .abbreviation import abbreviation_graph, initial_graph
from .letters import letters_graph
from .symbol import symbol_graph

BASE = {"ABBREVIATION": "abbreviations.tsv", "LETTERS": "initialisms.tsv",
        "SYMBOL": "symbols.tsv"}
EXTRA = {"ABBREVIATION": "abbreviations_extended.tsv", "LETTERS": "initialisms_extended.tsv",
         "SYMBOL": "symbols_extended.tsv"}


@lru_cache(maxsize=6)
def _extended(kind, candidates):
    base = {"ABBREVIATION": abbreviation_graph, "LETTERS": letters_graph,
            "SYMBOL": symbol_graph}[kind](candidates=candidates)
    graph = base | weighted_registry(EXTRA[kind], candidates)
    if kind == "ABBREVIATION":
        # Single capital Ukrainian initials only, never invented full names.
        graph |= initial_graph()
    return graph.optimize()


def lexical_extended_graph(kind, candidates=False):
    if kind not in BASE:
        raise ValueError("Unknown lexical class")
    return _extended(kind, candidates).copy()


@lru_cache(maxsize=2)
def _spell(script):
    if script not in ("uk", "latin"):
        raise ValueError("script must be uk or latin")
    pairs = [(r["letter"], r["spoken"]) for r in rows("alphabet.tsv") if r["script"] == script]
    atom = mapping(pairs + [(a.lower(), b) for a, b in pairs])
    gap = pynini.closure(pynutil.delete(HORIZONTAL), 0, 1)
    return (atom + pynini.closure(gap + pynutil.insert(" ") + atom, 0, 31)).optimize()


def spell_letters(raw, *, script="uk"):
    """Explicit spelling, 1..32 letters, optional horizontal separators."""
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)), _spell(script))


@lru_cache(maxsize=1)
def _explicit_symbols():
    # Punctuation-like forms require explicit semantic interpretation.
    return mapping([("*", "зірочка"), ("/", "коса риска"), (".", "крапка"),
                    ("?", "знак питання"), ("—", "тире"), ("-", "дефіс")])


def lexical_span_candidates(raw, *, kind, mode=None, script="uk", max_candidates=32):
    """Explicit span/class/mode request. KEEP is not successful interpretation."""
    from ..sentence_candidates import extract_candidates, MAX_CANDIDATES
    from ..candidates import Candidate
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    if kind not in BASE or type(max_candidates) is not int or not 1 <= max_candidates <= MAX_CANDIDATES:
        raise ValueError("Invalid lexical class or candidate limit")
    if mode == "KEEP":
        return [Candidate(raw, 0.0)]
    if mode is None:
        graph = lexical_extended_graph(kind, candidates=True)
    elif mode == "SPELL_LETTERS" and kind == "LETTERS":
        graph = _spell(script)
    elif mode == "SPELL_LETTERS" and kind == "ABBREVIATION":
        graph = initial_graph()
    else:
        valid = {"ABBREVIATION": ("EXPAND",), "LETTERS": ("EXPAND", "READ_AS_WORD"),
                 "SYMBOL": ("READ_SYMBOL",)}
        if mode not in valid[kind]:
            raise ValueError("Unsupported lexical reading mode")
        pairs = [(r["surface"], r["spoken"]) for f in (BASE[kind], EXTRA[kind])
                 for r in rows(f) if r["mode"] == mode]
        graph = mapping(pairs)
        if kind == "SYMBOL":
            graph |= _explicit_symbols()
        graph = graph.optimize()
    lattice = rewrite.rewrite_lattice(pynini.accep(pynini.escape(raw)), graph)
    return extract_candidates(lattice, max_candidates)
