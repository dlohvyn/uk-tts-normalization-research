"""Compile source-traceable lexical registries into weighted relations."""
import csv
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import ROOT

RESOURCE_DIR = ROOT / "data" / "lexical"


@lru_cache(maxsize=None)
def rows(filename):
    with (RESOURCE_DIR / filename).open(encoding="utf-8", newline="") as stream:
        records = tuple(csv.DictReader(stream, delimiter="\t"))
    if not records:
        raise ValueError(f"Empty lexical resource: {filename}")
    return records


def mapping(pairs):
    return pynini.string_map([(pynini.escape(a), pynini.escape(b))
                             for a, b in pairs]).optimize()


def weighted_registry(filename, candidates=False):
    defaults, alternatives = {}, {}
    for row in rows(filename):
        raw, spoken = row["surface"], row["spoken"]
        if not raw or not spoken or not row["source"] or not row["mode"]:
            raise ValueError(f"Incomplete lexical entry: {filename}")
        if row["priority"] == "0":
            if raw in defaults:
                raise ValueError(f"Multiple defaults: {raw}")
            defaults[raw] = spoken
        elif row["priority"] == "1":
            alternatives.setdefault(raw, set()).add(spoken)
        else:
            raise ValueError(f"Invalid priority: {raw}")
    if not defaults or set(alternatives) - set(defaults):
        raise ValueError(f"Alternative without default: {filename}")
    base = mapping(sorted(defaults.items()))
    if candidates:
        extra = [(raw, word) for raw, words in sorted(alternatives.items())
                 for word in sorted(words - {defaults[raw]})]
        if extra:
            base = base | pynutil.add_weight(mapping(extra), 1.0)
    return base.optimize()
