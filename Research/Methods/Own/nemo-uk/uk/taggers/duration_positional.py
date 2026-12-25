"""Explicit positional DURATION HM/HMS/MS, never automatic TIME selection."""
from functools import lru_cache
from itertools import combinations

import pynini
from pynini.lib import pynutil, rewrite

from ..graph_utils import DIGIT
from .cardinal import NONZERO
from .quantity import noun_forms, read_rows, unsigned_quantity_graph
from .temporal import bounded_quantity
from .ranges import RANGE_SEPARATOR

FORMATS = {"HM": ("hour", "minute"), "HMS": ("hour", "minute", "second"),
           "MS": ("minute", "second")}
COLON = pynutil.delete(":")
SPACE = pynutil.insert(" ")


def _join(parts):
    result = parts[0]
    for part in parts[1:]:
        result = result + COLON + part
    return result


def _render(fields, keep, nonzero_index=None):
    """Keep selected fields and delete only explicitly zero-valued fields."""
    parts = []
    for i, (relation, zero) in enumerate(fields):
        if i not in keep:
            part = pynutil.delete(zero)
        else:
            part = relation
            if i == nonzero_index:
                domain = pynini.project(relation.copy(), "input")
                part = pynini.compose(domain - zero, relation)
            if i != min(keep):
                part = SPACE + part
        parts.append(part)
    return _join(parts)


@lru_cache(maxsize=3)
def _fields(duration_format):
    units = {r["id"]: noun_forms(r) for r in read_rows("duration_units.tsv")}
    parts = []
    for i, name in enumerate(FORMATS[duration_format]):
        forms = units[name]
        if i == 0:
            # Canonical 0..999999999999 and conventional two-place padding;
            # grouping separators do not belong to positional fields.
            canonical = ("0" | NONZERO + pynini.closure(DIGIT, 0, 11))
            padded = pynutil.delete("0") + DIGIT
            relation = pynini.compose(canonical | padded, unsigned_quantity_graph(forms))
            zero = pynini.union("0", "00")
        else:
            relation = bounded_quantity(0, 59, forms)
            zero = pynini.accep("00")
        parts.append((relation.optimize(), zero.optimize()))
    return tuple(parts)


@lru_cache(maxsize=3)
def _primary(duration_format):
    fields = _fields(duration_format)
    return _render(fields, tuple(range(len(fields)))).optimize()


@lru_cache(maxsize=3)
def _simplified(duration_format):
    fields = _fields(duration_format)
    count = len(fields)
    branches = []
    for size in range(1, count):
        for keep in combinations(range(count), size):
            # At least one retained nonzero field. The all-zero case has
            # a distinct branch that retains the last written unit.
            for index in keep:
                branches.append(_render(fields, keep, nonzero_index=index))
    allzero = [pynutil.delete(zero) for _, zero in fields[:-1]]
    relation, zero = fields[-1]
    allzero.append(pynini.compose(zero, relation))
    branches.append(_join(allzero))
    return pynini.union(*branches).optimize()


def positional_duration_graph(duration_format, *, simplify=False, ranges=True):
    if duration_format not in FORMATS:
        raise ValueError("duration_format must be HM, HMS or MS")
    if type(simplify) is not bool or type(ranges) is not bool:
        raise TypeError("simplify and ranges must be boolean")
    primary = _primary(duration_format)
    graph = primary.copy()
    if ranges:
        graph |= primary + RANGE_SEPARATOR + primary
    if simplify:
        # Do not independently simplify range bounds in this initial policy.
        graph |= pynutil.add_weight(_simplified(duration_format), 1.0)
    return graph.optimize()


def read_positional_duration(raw, *, duration_format):
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)),
                                  positional_duration_graph(duration_format))


def positional_duration_candidates(raw, *, duration_format, simplify=False, max_candidates=32):
    from ..sentence_candidates import extract_candidates, MAX_CANDIDATES
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    if type(max_candidates) is not int or not 1 <= max_candidates <= MAX_CANDIDATES:
        raise ValueError("Invalid max_candidates")
    lattice = rewrite.rewrite_lattice(pynini.accep(pynini.escape(raw)),
                positional_duration_graph(duration_format, simplify=simplify))
    return extract_candidates(lattice, max_candidates)
