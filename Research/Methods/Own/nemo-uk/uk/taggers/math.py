"""Composable Ukrainian mathematical readings. No expression is evaluated."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from ..graph_utils import DIGIT, HORIZONTAL, NEMO_CHAR
from .expression_numbers import integer, proper_fraction, signed_number
from .ordinal import ordinal_graph
from .quantity import SPACE

_LATIN = dict(zip("abcdefghijklmnopqrstuvwxyz", (
    "а", "бе", "це", "де", "е", "еф", "ге", "аш", "і", "йот", "ка", "ель",
    "ем", "ен", "о", "пе", "ку", "ер", "ес", "те", "у", "ве", "дубль-ве",
    "ікс", "ігрек", "зет",
)))
_GREEK = dict(zip("αβγδεζηθικλμνξοπρστυφχψω", (
    "альфа", "бета", "гамма", "дельта", "епсилон", "дзета", "ета", "тета",
    "йота", "каппа", "лямбда", "мю", "ню", "ксі", "омікрон", "пі", "ро",
    "сигма", "тау", "іпсилон", "фі", "хі", "псі", "омега",
)))
_GREEK["ς"] = "сигма"
_SUPER = "⁰¹²³⁴⁵⁶⁷⁸⁹"
GAP = pynutil.delete(pynini.closure(HORIZONTAL, 0, 1))


def _map(mapping):
    return pynini.string_map([(pynini.escape(a), pynini.escape(b))
                               for a, b in mapping.items()]).optimize()


@lru_cache(maxsize=1)
def variable():
    letters = _LATIN | _GREEK
    return _map(letters | {k.upper(): v for k, v in letters.items()})


@lru_cache(maxsize=1)
def exponent():
    # A bounded ordinal domain prevents a power from swallowing a long code.
    digits = pynini.closure(DIGIT, 1, 3)
    ordinal = pynini.union(pynini.cross("0", "нульовому"),
                           pynini.compose(digits, ordinal_graph("n_loc"))).optimize()
    supers = _map(dict(zip(_SUPER, "0123456789")))
    supers = pynini.closure(supers, 1, 3)
    return (pynutil.delete("^") + ordinal |
            pynini.compose(supers, ordinal)).optimize()


@lru_cache(maxsize=6)
def atom(case="nom"):
    plain = (signed_number(case) | variable()).optimize()
    base = (signed_number("nom") | variable()).optimize()
    power = base + SPACE + pynutil.insert("у ") + exponent() + pynutil.insert(" степені")
    root = pynutil.delete("√") + GAP + pynutil.insert("квадратний корінь із ") + (
        signed_number("gen") | variable())
    return (plain | power | root).optimize()


def _operator(mapping):
    return GAP + _map({a: " " + b + " " for a, b in mapping.items()}) + GAP


@lru_cache(maxsize=1)
def math_graph():
    """Full expression relation, used by contextual classification and verbalization."""
    add = _operator({"+": "плюс", "-": "мінус", "−": "мінус", "±": "плюс-мінус"})
    mul = _operator({"×": "помножити на", "*": "помножити на",
                     "÷": "поділити на", "/": "поділити на"})
    # Read the written sequence without computing or reordering it.
    tail = (add + atom("nom") | mul + atom("acc")).optimize()
    inner = (atom("nom") + pynini.closure(tail)).optimize()
    group = (pynutil.delete("(") + GAP + pynutil.insert("відкрити дужку ") +
             inner + GAP + pynutil.delete(")") + pynutil.insert(" закрити дужку"))
    term = (atom("nom") | group).optimize()
    term_acc = (atom("acc") | group).optimize()
    chain = (term + pynini.closure(add + term | mul + term_acc)).optimize()
    equality = _operator({"=": "дорівнює", "!=": "не дорівнює", "≠": "не дорівнює",
                          "<=": "менше або дорівнює", "≤": "менше або дорівнює",
                          ">=": "більше або дорівнює", "≥": "більше або дорівнює"})
    compare = _operator({"<": "менше за", ">": "більше за"})
    rhs_dat = (proper_fraction("dat") | atom("dat") | group).optimize()
    rhs_acc = (proper_fraction("acc") | atom("acc") | group).optimize()
    # Require at least an operator, a root, a power or a group with an operator.
    operation = (term + pynini.closure(tail, 1)).optimize()
    relation = (chain + (equality + rhs_dat | compare + rhs_acc)).optimize()
    # Restrict single atoms to explicit roots and powers. Variables alone are plain text.
    root = pynutil.delete("√") + GAP + pynutil.insert("квадратний корінь із ") + (
        signed_number("gen") | variable())
    power = (signed_number("nom") | variable()) + SPACE + pynutil.insert("у ") + exponent() + pynutil.insert(" степені")
    return (operation | relation | root | power | group).optimize()


@lru_cache(maxsize=1)
def _protected_inputs():
    """Whole-token dates, codes, phone-like strings and scientific notation."""
    digits = pynini.closure(DIGIT, 1)
    short = pynini.closure(DIGIT, 1, 2)
    date = pynini.closure(DIGIT, 1, 4) + (
        pynini.closure("-" + short, 2, 3) |
        pynini.closure("/" + short, 1, 1) + "/" + pynini.closure(DIGIT, 2, 4))
    # Also protect day/month/year forms whose final component has four digits.
    date |= short + "-" + short + "-" + pynini.closure(DIGIT, 4, 4)
    code = pynini.union(*tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) + "-" + pynini.closure(DIGIT, 2)
    phone = "+" + pynini.closure(DIGIT, 3, 3) + "-" + digits + pynini.closure("-" + digits)
    number = pynini.closure(pynini.union("+", "-", "−"), 0, 1) + digits + (
        pynini.closure(pynini.union(".", ",") + digits, 0, 1))
    scientific = (number + GAP + pynini.union("×", "*") + GAP + "10" +
        (pynini.closure(pynini.union(*tuple(_SUPER)), 1) | "^" + digits))
    return pynini.union(date, code, phone, scientific).optimize()


def _bare_division():
    digits = pynini.closure(DIGIT, 1)
    number = digits + pynini.closure("," + digits, 0, 1)
    return (pynini.closure(pynini.union("+", "-", "−"), 0, 1) +
            number + GAP + "/" + GAP + number).optimize()


def _restrict(graph, excluded):
    domain = pynini.arcmap(pynini.project(graph.copy(), "input"), map_type="rmweight")
    excluded = pynini.arcmap(pynini.project(excluded.copy(), "input"), map_type="rmweight")
    excluded = pynini.determinize(excluded.rmepsilon()).optimize()
    return pynini.compose((domain - excluded).optimize(), graph).optimize()


@lru_cache(maxsize=1)
def contextual_math_graph():
    """Math with a cue, excluding structured strings and bare numeric fractions."""
    return _restrict(math_graph(), _protected_inputs() | _bare_division())


@lru_cache(maxsize=1)
def division_math_graph():
    """Bare numeric division is licensed by an explicit division or operation cue."""
    return pynini.compose(_bare_division(), math_graph()).optimize()


@lru_cache(maxsize=1)
def strong_math_graph():
    """Only unambiguous notation is eligible without a nearby math cue."""
    graph = math_graph()
    char = pynini.closure(NEMO_CHAR)
    strong = ((pynini.closure(NEMO_CHAR, 1) + pynini.union("+", "−") + char) |
              (char + pynini.union("÷", "!=", "<", ">", "≤", "≥", "≠",
                                   "√", "^", *tuple(_SUPER)) + char))
    domain = pynini.arcmap(pynini.project(graph.copy(), "input"), map_type="rmweight")
    eligible = pynini.intersect(domain, strong).optimize()
    return _restrict(pynini.compose(eligible, graph), _protected_inputs() | _bare_division())
