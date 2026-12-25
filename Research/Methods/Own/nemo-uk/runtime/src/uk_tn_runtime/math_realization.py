"""Read bounded, source-local mathematical notation without evaluating it.

Ambiguous ASCII minus, slash and multiplication require mathematical context.
The parser preserves the written order and parentheses and never computes a
result. Unsupported or incomplete expressions retain the preceding selection.
"""
from functools import lru_cache
import re

from uk_tn_runtime.compound_quantities import (
    _COPY, number, one, ordinal_graph_for, parse_number, fraction_words,
    realize as realize_spans,
)
from uk_tn_runtime.measure_realization import decimal
from uk_tn_runtime.temporal_digit_context import local_context
from uk_tn_runtime.temporal_realization import _read
from pynini.lib import rewrite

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
_LETTERS = "a-zA-Z" + "".join(_GREEK) + "".join(x.upper() for x in _GREEK)
_SUPERS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_SUPER_TABLE = str.maketrans(_SUPERS, "0123456789")
_H = r"[ \t\u00a0\u202f]*"
_NUM = r"[0-9]{1,15}(?:[.,][0-9]{1,6})?"
_VAR = "[" + _LETTERS + "]"
_OP = r"(?:>=|<=|!=|[+−×*÷/=< >≤≥≠±-])".replace(" ", "")
_REL = {"=", "<", ">", "<=", ">=", "!=", "≤", "≥", "≠"}
_TOKEN = re.compile(_NUM + "|" + _VAR + "|[" + _SUPERS + r"]+|>=|<=|!=|[()+−×*÷/=< >≤≥≠±^√-]")
_CUE = re.compile(
    r"\b(?:математ\w*|обчисл\w*|вираз\w*|формул\w*|додай\w*|додат\w*|"
    r"віднім\w*|різниц\w*|сум(?:а|у|и|ою)|добут\w*|множ\w*|ділен\w*|"
    r"поділ\w*|частк\w*|операці\w*|рівніст\w*|нерівніст\w*|порівня\w*|"
    r"порівняй\w*|степен\w*|корін\w*|змінн\w*|співвідношенн\w*)\b", re.I,
)
_FRACTION_CONTEXT = re.compile(r"\b(?:дроб\w*|дріб\w*|частк\w*)\b", re.I)
_DIVISION_CONTEXT = re.compile(r"\b(?:ділен\w*|поділ\w*|операці\w*|вираз\w*)\b", re.I)
_TOLERANCE = re.compile(r"\b(?:допуск\w*|похиб\w*|коефіцієнт\w*|діаметр\w*)\b", re.I)
_STRUCTURED = re.compile(r"(?:https?://|www\.)[^\s«»<>]+|[^\s«»<>@]+@[^\s«»<>@]+|`[^`\n]+`", re.I)
_SCIENTIFIC = re.compile(r"[0-9]+(?:[.,][0-9]+)?[×*]10(?:\^[0-9]+|[" + _SUPERS + r"]+)")
_NON_MATH = re.compile(
    r"\b(?:розмір\w*|габарит\w*|роздільн\w*|диспле\w*|екран\w*|"
    r"телефон\w*|номер\w*|артикул\w*|ідентифікатор\w*|парол\w*|"
    r"код\w*|дат[аиіу]|адрес\w*|версі\w*)\b", re.I,
)


@lru_cache(maxsize=1)
def _pattern():
    # The grammar is deliberately bounded. Parsing below validates the match.
    exponent = r"(?:(?:" + _H + r"\^[0-9]{1,3})|[" + _SUPERS + r"]{1,3})?"
    term = r"(?:" + _NUM + "|" + _VAR + ")" + exponent
    for _ in range(2):
        group = r"\(" + _H + term + r"(?:" + _H + _OP + _H + term + r"){0,7}" + _H + r"\)"
        term = r"(?:(?:√" + _H + r")?(?:" + _NUM + "|" + _VAR + "|" + group + r")" + exponent + r")"
    signed = r"(?:[+−-]" + _H + r")?" + term
    body = signed + r"(?:" + _H + _OP + _H + signed + r"){0,7}"
    # Avoid fragments inside words, dates, identifiers, URLs or a longer expression.
    left = r"(?<![\w.,/:@#^+−×*÷=<>≤≥≠±√⁄₀₁₂₃₄₅₆₇₈₉(\-])"
    right = r"(?![\w/:@#^+−×*÷=<>≤≥≠±√⁄₀₁₂₃₄₅₆₇₈₉)\-]|[.,][0-9])"
    return re.compile(left + body + right)


class Parser:
    def __init__(self, source):
        self.tokens = [t for t in _TOKEN.findall(source) if not t.isspace()]
        self.pos = 0
        self.complexity = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ""

    def take(self):
        t = self.peek()
        if not t:
            raise ValueError("Incomplete expression")
        self.pos += 1
        return t

    def parse(self):
        tree = self.relation()
        if self.peek() or not self.complexity:
            raise ValueError("Not a complete mathematical expression")
        return tree

    def relation(self):
        a = self.sum()
        if self.peek() in _REL:
            op = self.take()
            self.complexity += 1
            a = (op, a, self.sum())
        return a

    def sum(self):
        a = self.product()
        while self.peek() in ("+", "-", "−", "±"):
            op = self.take()
            self.complexity += 1
            a = (op, a, self.product())
        return a

    def product(self):
        a = self.unary()
        while self.peek() in ("×", "*", "÷", "/"):
            op = self.take()
            self.complexity += 1
            a = (op, a, self.unary())
        return a

    def unary(self):
        if self.peek() in ("+", "-", "−", "√"):
            op = self.take()
            if op == "√":
                self.complexity += 1
            return ("unary", op, self.unary())
        t = self.take()
        if t == "(":
            a = self.relation()
            if self.take() != ")":
                raise ValueError("Unbalanced parentheses")
            a = ("group", a)
        elif re.fullmatch(_NUM, t):
            a = ("number", t)
        elif re.fullmatch(_VAR, t):
            a = ("variable", t)
        else:
            raise ValueError("Invalid operand")
        t = self.peek()
        if t and all(c in _SUPERS for c in t):
            self.take()
            self.complexity += 1
            a = ("power", a, t.translate(_SUPER_TABLE))
        elif t == "^":
            self.take()
            exponent = self.take()
            if not re.fullmatch(r"[0-9]{1,3}", exponent):
                raise ValueError("Unsupported exponent")
            self.complexity += 1
            a = ("power", a, exponent)
        return a


def _numeric(raw, case, locale):
    sign, n, frac = parse_number(raw, locale)
    if sign:
        raise ValueError("Sign belongs to the expression")
    return number(n, case, "m") if frac is None else decimal(n, frac, case)


def _fraction(node, case):
    if node[0] != "/" or node[1][0] != "number" or node[2][0] != "number":
        return None
    a, b = node[1][1], node[2][1]
    if not a.isascii() or not b.isascii() or not a.isdigit() or not b.isdigit():
        return None
    n, d = int(a), int(b)
    if not 0 < n < d <= 9999:
        return None
    if case in ("nom", "acc", "gen"):
        return fraction_words(a + "/" + b, case)
    if case != "dat":
        return None
    form = "f_dat" if one(n) else "pl_dat"
    denominator = rewrite.one_top_rewrite(str(d), ordinal_graph_for(form))
    return number(n, "dat", "f") + " " + denominator


def _render(node, case="nom", locale=None):
    kind = node[0]
    if kind == "number":
        return _numeric(node[1], case, locale)
    if kind == "variable":
        return (_LATIN | _GREEK)[node[1].lower()]
    if kind == "group":
        return "відкрити дужку " + _render(node[1], "nom", locale) + " закрити дужку"
    if kind == "power":
        raw = node[2]
        if len(raw) > 1 and raw[0] == "0":
            raise ValueError("Noncanonical exponent")
        n = int(raw)
        ordinal = "нульовому" if n == 0 else _read("ordinal", n, "n_loc")
        return _render(node[1], "nom", locale) + " у " + ordinal + " степені"
    if kind == "unary":
        if node[1] == "√":
            return "квадратний корінь із " + _render(node[2], "gen", locale)
        return ("плюс " if node[1] == "+" else "мінус ") + _render(node[2], case, locale)
    if kind in _REL:
        op = {"=": "дорівнює", "<": "менше за", ">": "більше за",
              "<=": "менше або дорівнює", "≤": "менше або дорівнює",
              ">=": "більше або дорівнює", "≥": "більше або дорівнює",
              "!=": "не дорівнює", "≠": "не дорівнює"}[kind]
        rhs_case = "acc" if kind in ("<", ">") else "dat"
        rhs = _fraction(node[2], rhs_case) or _render(node[2], rhs_case, locale)
        return _render(node[1], "nom", locale) + " " + op + " " + rhs
    op = {"+": "плюс", "-": "мінус", "−": "мінус", "±": "плюс-мінус",
          "×": "помножити на", "*": "помножити на",
          "÷": "поділити на", "/": "поділити на"}[kind]
    rhs_case = "acc" if kind in ("×", "*", "÷", "/") else "nom"
    return _render(node[1], "nom", locale) + " " + op + " " + _render(node[2], rhs_case, locale)


def expressions(text, locale=None):
    structured = [m.span() for m in _STRUCTURED.finditer(text)]
    for m in _pattern().finditer(text):
        if any(a < m.end() and m.start() < b for a, b in structured):
            continue
        raw = m.group()
        left, right = local_context(text, m.start(), m.end())
        context = left + " " + right
        if _COPY.search(context):
            continue
        cue = bool(_CUE.search(context))
        standalone = not (text[:m.start()].strip() or text[m.end():].strip(" \t\r\n.!?"))
        # Slash can be a date/fraction, hyphen a range/identifier, and
        # multiplication a dimension. Require local evidence for these forms.
        if any(c in raw for c in "-/×*") and not (cue or standalone or re.search(r"[=<>≤≥≠±+]", raw)):
            continue
        if _NON_MATH.search(context) and not cue:
            continue
        # A bare numeric slash is usually a fraction or date. Leave its
        # interpretation to the existing selector without division evidence.
        if (re.fullmatch(r"[+−-]?[0-9]+(?:[.,][0-9]+)?[ \t]*/[ \t]*[0-9]+(?:[.,][0-9]+)?", raw)
                and not _DIVISION_CONTEXT.search(context)):
            continue
        if "/" in raw and not standalone and not _DIVISION_CONTEXT.search(context):
            if not re.search(r"[=<>≤≥≠±×*÷^]", raw) and not re.search(
                    r"[0-9a-zA-Zα-ω][ \t]*[+−-]", raw):
                continue
        if "/" in raw and _FRACTION_CONTEXT.search(context) and not _DIVISION_CONTEXT.search(context) and not re.search(r"[=<>≤≥≠]", raw):
            continue
        if re.fullmatch(r"[0-9]{1,4}(?:-[0-9]{1,2}){2,3}", raw):
            continue
        if "±" in raw and (_TOLERANCE.search(context) or
                not (cue or standalone or re.search(_VAR, raw))):
            continue
        if _SCIENTIFIC.fullmatch(raw):
            continue
        if re.fullmatch(_VAR + r"[" + _SUPERS + r"]+", raw) and re.search(r"[0-9]\s+$", text[:m.start()]):
            continue
        if "=" in raw and not (cue or standalone or re.search(r"[<>≤≥≠!]", raw)):
            continue
        try:
            tree = Parser(raw).parse()
            spoken = _render(tree, locale=locale)
        except (ValueError, KeyError, rewrite.Error):
            continue
        yield m.start(), m.end(), "MATH", spoken


def realize(analysis, selection, protected=(), max_candidates=32):
    return realize_spans(analysis, selection, protected, max_candidates,
                         expression_source=expressions, reason="math_realization")
