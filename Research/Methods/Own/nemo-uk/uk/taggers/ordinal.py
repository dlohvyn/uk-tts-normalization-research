"""Composable ordinal morphology; canonical integers 1..9999."""
import csv
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import ROOT
from .cardinal import NONZERO, cardinal_graph, lexicon

SPACE = pynutil.insert(" ")
HYPHENS = ("-", "‐", "‑")


@lru_cache(maxsize=1)
def _resources():
    root = ROOT / "data" / "numbers"
    with (root / "ordinal_stems.tsv").open(encoding="utf-8", newline="") as stream:
        stems = tuple(csv.DictReader(stream, delimiter="\t"))
    with (root / "ordinal_endings.tsv").open(encoding="utf-8", newline="") as stream:
        forms = tuple(csv.DictReader(stream, delimiter="\t"))
    return stems, forms


def suffix(word):
    """Conventional abbreviated ending: one final consonant/ї/ю, else two."""
    return word[-1:] if word[-1] not in "аеєиіїоуюя" or word[-1] in "їю" else word[-2:]


def _atoms(kind, form=None, candidates=False):
    stems, forms = _resources()
    mappings = {}
    if form is not None:
        forms = tuple(row for row in forms if row["form"] == form)
        if not forms:
            raise ValueError(f"Unsupported ordinal form: {form}")
    for row in stems:
        if row["kind"] != kind:
            continue
        for ending in forms:
            word = row["stem"] + ending[row["group"]]
            inputs = [row["input"]] if form is not None else [
                row["input"] + hyphen + suffix(word) for hyphen in HYPHENS
            ]
            for raw in inputs:
                outputs = mappings.setdefault(raw, [])
                if word not in outputs:
                    outputs.append(word)
    # Resource row order defines the deterministic default for an ambiguous
    # suffix. Alternatives have unit cost, not learned probabilities.
    base = pynini.string_map([(raw, words[0]) for raw, words in mappings.items()])
    extra = [(raw, word) for raw, words in mappings.items() for word in words[1:]]
    if candidates and extra:
        base |= pynutil.add_weight(pynini.string_map(extra), 1.0)
    return base.optimize()


def _compose(form=None, candidates=False):
    units = _atoms("unit", form, candidates)
    teens = _atoms("teen", form, candidates)
    tens_exact = _atoms("ten", form, candidates)
    hundreds_exact = _atoms("hundred", form, candidates)
    thousands_exact = _atoms("thousand", form, candidates)
    tens = lexicon("tens_prefix") + SPACE + units
    two = teens | tens_exact | tens
    hundreds = lexicon("hundreds_prefix") + SPACE + (
        pynutil.delete("0") + units | two
    )
    three = hundreds_exact | hundreds
    # Leading thousand coefficient is nominative; only the final ordinal
    # component inflects. Exact multiples use lexical compound stems.
    thousand_prefix = pynini.compose(
        NONZERO + pynutil.insert("000"), cardinal_graph()
    )
    remainder = (pynutil.delete("00") + units |
                 pynutil.delete("0") + two | three)
    return (units | two | three | thousands_exact |
            thousand_prefix + SPACE + remainder).optimize()


def ordinal_graph(form="m_nom"):
    """Bare positive integer -> ordinal in an explicitly selected form."""
    return _compose(form=form)


def written_ordinal_graph(candidates=False):
    """Suffixed positive integer -> ordinal; ambiguous suffixes may expand."""
    return _compose(candidates=candidates)


def ordinal_candidate_graph():
    return written_ordinal_graph(candidates=True)
