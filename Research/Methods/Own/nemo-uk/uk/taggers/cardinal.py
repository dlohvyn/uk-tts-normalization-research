"""Compositional Ukrainian cardinal WFSTs (0..999,999,999,999).

Explicit grammatical features; default sentence normalization unchanged.
"""
import csv
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import GraphFst, ROOT, field, DIGIT, GROUP_SEPARATORS

NONZERO = pynini.union(*"123456789").optimize()
SPACE = pynutil.insert(" ")
CASES = ("nom", "gen", "dat", "acc", "ins", "loc")
ANIMACIES = ("inanimate", "animate")
GENDERS = ("m", "f", "n")


def validate_features(case, gender, animacy="inanimate"):
    if case not in CASES or gender not in GENDERS or animacy not in ANIMACIES:
        raise ValueError(f"Unsupported cardinal features: {case}/{gender}/{animacy}")



def lexicon(name):
    return pynini.string_file(str(ROOT / "data" / "numbers" / (name + ".tsv")))


def triad_graphs(feminine=False, *, case="nom", gender=None, animacy="inanimate"):
    """Return nonzero canonical and zero-padded three-digit transducers."""
    gender = gender or ("f" if feminine else "m")
    validate_features(case, gender, animacy)
    if case in ("nom", "acc"):
        units = lexicon("digits")
        if gender == "f":
            units = (lexicon("digits_feminine") |
                     pynini.compose(pynini.union(*"3456789"), units))
        elif gender == "n":
            units = (lexicon("digits_neuter") |
                     pynini.compose(pynini.union(*"23456789"), units))
        if case == "acc":
            units = accusative_units(units, gender, animacy)
        teens = lexicon("teens")
        tens = lexicon("tens_prefix")
        hundreds = lexicon("hundreds_prefix")
    else:
        units = atom_graph("digit", case, gender)
        teens = atom_graph("teen", case, gender)
        tens = atom_graph("ten", case, gender)
        hundreds = atom_graph("hundred", case, gender)
    zero = pynutil.delete("0")
    two = teens | (tens + (zero | (SPACE + units)))
    remainder = (pynutil.delete("00") | (zero + SPACE + units) |
                 (SPACE + two))
    three = hundreds + remainder
    canonical = (units | two | three).optimize()
    padded = (pynutil.delete("00") + units |
              zero + two | three).optimize()
    return canonical, padded


def agreement_domains():
    """Partition input triads by final digits, excluding 11..14."""
    prefix = pynini.closure(DIGIT)
    one = ((prefix + "1") - (prefix + "11").optimize()).optimize()
    few = ((prefix + pynini.union(*"234")) -
           (prefix + pynini.union("12", "13", "14")).optimize()).optimize()
    many = prefix - (one | few).optimize()
    return tuple(g.optimize() for g in (one, few, many))


def accusative_units(nominative, gender, animacy):
    """Override only terminal digits with an explicit accusative paradigm."""
    path = ROOT / "data" / "numbers" / "accusative_units.tsv"
    with path.open(encoding="utf-8", newline="") as stream:
        mappings = {row["input"]: row["spoken"]
                    for row in csv.DictReader(stream, delimiter="\t")
                    if row["gender"] == gender and row["animacy"] == animacy}
    if set(mappings) != set("1234"):
        raise ValueError(f"Incomplete accusative forms: {gender}/{animacy}")
    return (pynini.string_map(sorted(mappings.items())) |
            pynini.compose(pynini.union(*"56789"), nominative)).optimize()


@lru_cache(maxsize=1)
def morphology_rows():
    path = ROOT / "data" / "numbers" / "cardinal_morphology.tsv"
    with path.open(encoding="utf-8", newline="") as stream:
        return tuple(csv.DictReader(stream, delimiter="\t"))


def atom_graph(kind, case, gender):
    rows = morphology_rows()
    mappings = {}
    for row in rows:
        if row["kind"] == kind and row["gender"] == "*":
            mappings[row["input"]] = row[case]
    for row in rows:
        if row["kind"] == kind and row["gender"] == gender:
            mappings[row["input"]] = row[case]
    expected = {"zero": {"0"}, "digit": set("123456789"),
                "teen": {str(i) for i in range(10, 20)},
                "ten": set("23456789"), "hundred": set("123456789")}
    if set(mappings) != expected[kind] or not all(mappings.values()):
        raise ValueError(f"Incomplete morphology for {kind}/{case}/{gender}")
    return pynini.string_map(sorted(mappings.items())).optimize()


def magnitude_forms(case="nom"):
    if case == "acc":
        path = ROOT / "data" / "numbers" / "magnitudes_acc.tsv"
        with path.open(encoding="utf-8", newline="") as stream:
            return {int(level): (gender, one, few, many)
                    for level, gender, one, few, many in csv.reader(stream, delimiter="\t")}
    if case != "nom":
        path = ROOT / "data" / "numbers" / "magnitude_morphology.tsv"
        with path.open(encoding="utf-8", newline="") as stream:
            forms = {int(row["level"]): (row["gender"], row["singular"],
                     row["plural"], row["plural"])
                     for row in csv.DictReader(stream, delimiter="\t")
                     if row["case"] == case}
        if set(forms) != {1, 2, 3}:
            raise ValueError(f"Incomplete magnitude morphology for {case}")
        return forms
    path = ROOT / "data" / "numbers" / "magnitudes.tsv"
    with path.open(encoding="utf-8", newline="") as stream:
        return {int(level): (gender, one, few, many)
                for level, gender, one, few, many in csv.reader(stream, delimiter="\t")}


def magnitude_graph(level, padded, triads, domains, forms):
    """A nonzero group followed by its magnitude with internal agreement."""
    gender, *words = forms[level]
    graph = triads[gender][int(padded)]
    omit = pynini.accep("001" if padded else "1")
    alternatives = []
    for index, (domain, word) in enumerate(zip(domains, words)):
        if level == 1 and index == 0:
            domain = domain - omit
            # Reading policy: exact 1000 is 'тисяча', not 'одна тисяча'.
            alternatives.append(pynini.cross("001" if padded else "1", word))
        alternatives.append(pynini.compose(domain, graph) + SPACE + pynutil.insert(word))
    return pynini.union(*alternatives).optimize()


def unsigned_integer_graph(case="nom", gender="m", animacy="inanimate"):
    """Canonical ASCII integer -> words, with at most four triads."""
    validate_features(case, gender, animacy)
    # Magnitude nouns are inanimate, irrespective of the counted noun.
    triads = {g: triad_graphs(case=case, gender=g) for g in sorted({"m", "f", gender})}
    domains = agreement_domains()
    forms = magnitude_forms(case)
    canonical, padded = (triad_graphs(case=case, gender=gender, animacy=animacy)
                         if case == "acc" and animacy == "animate" else triads[gender])
    empty_group = pynutil.delete("000")
    tails = {0: (empty_group | SPACE + padded).optimize()}
    for level in sorted(forms):
        tails[level] = (empty_group | SPACE + magnitude_graph(
            level, True, triads, domains, forms)).optimize()

    zero = lexicon("zero") if case in ("nom", "acc") else atom_graph("zero", case, gender)
    alternatives = [zero, canonical]
    for level in sorted(forms):
        graph = magnitude_graph(level, False, triads, domains, forms)
        for lower in range(level - 1, -1, -1):
            graph = graph + tails[lower]
        alternatives.append(graph)
    return pynini.union(*alternatives).optimize()


def integer_format_graph():
    """Accept canonical or consistently grouped ASCII digits; remove separators."""
    canonical = pynini.accep("0") | (NONZERO + pynini.closure(DIGIT, 0, 11))
    first = NONZERO + pynini.closure(DIGIT, 0, 2)
    triad = pynini.closure(DIGIT, 3, 3)
    grouped = [first + pynini.closure(pynutil.delete(sep) + triad, 1, 3)
               for sep in GROUP_SEPARATORS]
    return pynini.union(canonical, *grouped).optimize()


def cardinal_graph(case="nom", gender="m", animacy="inanimate"):
    """Compile one deterministic form for explicit grammatical features."""
    validate_features(case, gender, animacy)
    number = pynini.compose(integer_format_graph(), unsigned_integer_graph(case, gender, animacy))
    sign = pynini.closure(lexicon("signs") + SPACE, 0, 1)
    return (sign + number).optimize()


class CardinalFst(GraphFst):
    def __init__(self, deterministic=True):
        if not deterministic:
            raise NotImplementedError("Ukrainian MVP is deterministic only")
        super().__init__(name="cardinal", kind="classify", deterministic=deterministic)
        self.graph = cardinal_graph()
        self.fst = self.add_tokens(field("integer", self.graph)).optimize()
