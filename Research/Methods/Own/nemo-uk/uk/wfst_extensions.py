"""Opt-in finite-state classification and verbalization for P2.1–P2.3.

The existing sentence classifier remains a complete fallback. New expression
segments carry explicit token classes into the verbalizer. Context cues and
all expression readings are compiled to WFSTs.
"""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from .graph_utils import (CHUNK, LEFT, RIGHT, NEMO_CHAR, DIGIT, HORIZONTAL, GraphFst, field, read_field,
                          literal_union, delete_space, delete_extra_space, SENTENCE_SPACE)
from .taggers.math import (math_graph, strong_math_graph, contextual_math_graph,
                           division_math_graph, variable)
from .taggers.measure_expression import (measure_graph, measure_case_graph,
                                          unitless_dimension, unitless_ratio)

CASES = ("gen", "acc", "dat", "ins", "loc")
NAMES = ("math", "measureexpr", *("measure" + c for c in CASES), "measuredim", "measureratio")


@lru_cache(maxsize=12)
def relation(name, contextual=True):
    if name == "math":
        return math_graph() if contextual else strong_math_graph()
    if name == "measureexpr":
        return measure_graph()
    if name == "measuredim":
        return unitless_dimension()
    if name == "measureratio":
        return unitless_ratio()
    if name.startswith("measure") and name[7:] in CASES:
        return measure_case_graph(name[7:])
    raise ValueError("Unknown expression class: " + name)


def tagged(name, *, raw, contextual=True, graph=None):
    if graph is None:
        graph = relation(name, contextual)
    if raw:
        graph = pynini.project(graph.copy(), "input").optimize()
    return GraphFst(name=name, kind="classify", deterministic=True).add_tokens(field("value", graph))


_CYR = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
_LETTERS = literal_union(_CYR + _CYR.upper())
_END = pynini.union(".", "!", "?", ";").optimize()
_NONTERMINAL = (CHUNK - (pynini.closure(NEMO_CHAR) + _END)).optimize()


def _words(exact=(), stems=()):
    def variants(s):
        return (s, s[:1].upper() + s[1:], s.upper())
    choices = [pynini.accep(pynini.escape(v)) for s in exact for v in variants(s)]
    choices += [pynini.accep(pynini.escape(v)) + pynini.closure(_LETTERS)
                for s in stems for v in variants(s)]
    return (LEFT + pynini.union(*choices) + RIGHT).optimize()


def _contextual_units(*, raw, left, right, sep):
    wrap = lambda body: pynutil.insert("tokens { ") + body + pynutil.insert(" }")
    def cue(graph):
        graph = (graph - (pynini.closure(NEMO_CHAR) + _END)).optimize()
        return wrap(pynutil.add_weight(field("name", graph), 100.0))
    def tag(name, cost, graph=None):
        if name == "math" and graph is None:
            graph = contextual_math_graph()
        return wrap(pynutil.add_weight(left + tagged(name, raw=raw, graph=graph) + right, cost))
    gen = _words(exact=("до", "від", "після", "без", "близько", "менше", "більше",
                        "протягом", "упродовж", "бракує", "бракувало", "досяг", "досягла", "досягло"))
    acc = _words(exact=("на", "за", "через", "понад", "дали", "витратили", "коштує",
                        "коштував", "сплатили", "заплатили", "виділили", "виділив", "виділила", "виділено"))
    dat = _words(exact=("дорівнює", "дорівнював", "дорівнювала", "відповідає"))
    ins = _words(exact=("обмежилися", "обмежився", "обмежилася", "задовольнилися",
                        "обмежили", "обмежив", "обмежила", "обмежено"))
    loc = _words(stems=("наполяг", "зупини", "зупиня", "поставил", "розташовал", "перебува"))
    on = cue(_words(exact=("на",)))
    height = cue(_words(exact=("висоті", "відстані", "рівні")))
    direct = (cue(gen) + sep + tag("measuregen", .35),
              on + sep + height + sep + tag("measuregen", .1),
              cue(loc) + sep + on + sep + tag("measureloc", .1),
              cue(acc) + sep + tag("measureacc", .45),
              cue(dat) + sep + tag("measuredat", .35),
              cue(ins) + sep + tag("measureins", .35))
    plain = wrap(pynutil.add_weight(field("name", _NONTERMINAL), 100.0))
    def nearby(cues, name, cost, distance, graph=None):
        return (cue(cues) + sep + pynini.closure(plain + sep, 0, distance) + tag(name, cost, graph))
    dimensions = _words(stems=("розмір", "габарит", "роздільн", "диспле", "екран"))
    ratios = _words(stems=("співвідношенн", "пропорці", "аспект"))
    maths = _words(stems=("математ", "обчисл", "вираз", "формул", "додай", "додат",
                           "віднім", "різниц", "добут", "множ", "ділен", "поділ",
                           "операці", "рівніст", "нерівніст", "степен", "корін", "змінн"))
    divisions = _words(stems=("ділен", "поділ", "операці", "вираз"))
    return pynini.union(*direct, nearby(dimensions, "measuredim", .05, 4),
                        nearby(ratios, "measureratio", .05, 4),
                        nearby(maths, "math", .5, 8),
                        nearby(divisions, "math", .49, 8, division_math_graph()))


def separated_closure(unit, separator, final_extra=None):
    """Repeat units, optionally allowing an additional sentence-final path."""
    result = unit.copy()
    original_states = result.num_states()
    start = result.start()
    if start < 0 or separator.start() < 0:
        raise ValueError("Empty unit or separator graph")
    offset = original_states
    for _ in range(separator.num_states()):
        result.add_state()
    zero = pynini.Weight.zero(result.weight_type())
    separator_start = offset + separator.start()
    for state in range(original_states):
        final = result.final(state)
        if final != zero:
            result.add_arc(state, pynini.Arc(0, 0, final, separator_start))
    extra_start = None
    if final_extra is not None:
        extra_offset = result.num_states()
        for _ in range(final_extra.num_states()):
            result.add_state()
        extra_start = extra_offset + final_extra.start()
        for state in range(final_extra.num_states()):
            for arc in final_extra.arcs(state):
                result.add_arc(extra_offset + state, pynini.Arc(
                    arc.ilabel, arc.olabel, arc.weight, extra_offset + arc.nextstate))
            result.set_final(extra_offset + state, final_extra.final(state))
        result.add_arc(start, pynini.Arc(0, 0, pynini.Weight.one(result.weight_type()), extra_start))
    for state in range(separator.num_states()):
        for arc in separator.arcs(state):
            result.add_arc(offset + state, pynini.Arc(
                arc.ilabel, arc.olabel, arc.weight, offset + arc.nextstate))
        final = separator.final(state)
        if final != zero:
            result.add_arc(offset + state, pynini.Arc(0, 0, final, start))
            if extra_start is not None:
                result.add_arc(offset + state, pynini.Arc(0, 0, final, extra_start))
    return result


@lru_cache(maxsize=2)
def protected_sentence_domain(english_locale=False):
    """Recognize literal-copy requests, opaque labels and model identifiers."""
    space = pynini.closure(SENTENCE_SPACE, 1)
    any_text = pynini.closure(NEMO_CHAR)
    words = lambda *items: _words(exact=items)
    phrases = (
        words("дослівно", "код", "коду", "кодом", "пароль", "пароля", "телефон",
              "телефону", "артикул", "ідентифікатор", "скопіюйте"),
        words("без") + space + words("змін"),
        _words(stems=("залиш",)) + space + words("як") + space + words("є"),
        words("не") + space + _words(stems=("читай", "читайт", "прочитай", "розшифров")),
    )
    before = pynini.closure(SENTENCE_SPACE) | any_text + space
    after = pynini.closure(SENTENCE_SPACE) | space + any_text
    upper = pynini.union(*tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
    # A code such as "LM 7 A" must retain its identifier reading.
    identifier = (LEFT + pynini.closure(upper, 2, 8) + space +
                  pynini.closure(DIGIT, 1, 6) + space +
                  pynini.closure(upper, 1, 3) + RIGHT)
    graph = before + pynini.union(*phrases, identifier) + after
    if english_locale:
        # The Ukrainian expression graphs interpret commas as decimals.
        # Preserve the existing locale-aware path for ambiguous English numbers.
        any_text = pynini.closure(NEMO_CHAR)
        graph |= any_text + DIGIT + "," + DIGIT + any_text
    return pynini.determinize(graph.rmepsilon()).optimize()


def _identifier_context_units(*, raw, left, right, sep):
    from .taggers.identifier import (bare_version_graph, contextual_identifier_graph,
                                     spaced_identifier_graph)
    wrap = lambda body: pynutil.insert("tokens { ") + body + pynutil.insert(" }")
    def cue(graph):
        return wrap(pynutil.add_weight(field("name", graph), 100.0))
    def identifier(graph):
        return wrap(pynutil.add_weight(
            left + tagged("identifier", raw=raw, graph=graph) + right, .35))
    plain = wrap(pynutil.add_weight(field("name", _NONTERMINAL), 100.0))
    code = _words(exact=("код", "коду", "кодом", "коді", "ідентифікатор",
                         "ідентифікатора", "ідентифікатором", "артикул", "артикулу"))
    model = _words(exact=("модель", "моделі", "моделлю", "стандарт", "стандарту"))
    version = _words(stems=("версі", "реліз", "прошив"))
    def nearby(words, graph):
        return (cue(words) + sep + pynini.closure(plain + sep, 0, 4) +
                identifier(graph))
    # "Номер" alone can introduce a cardinal, a telephone number or a code.
    return (nearby(code, contextual_identifier_graph()) |
            nearby(model, spaced_identifier_graph()) | nearby(version, bare_version_graph()))


@lru_cache(maxsize=2)
def _identifier_blocked_domain(english_locale=False):
    """Keep copy requests and private labels on the existing pipeline."""
    space = pynini.closure(SENTENCE_SPACE, 1)
    any_text = pynini.closure(NEMO_CHAR)
    words = lambda *items: _words(exact=items)
    phrases = (
        words("дослівно", "скопіюйте", "пароль", "пароля", "телефон", "телефону"),
        words("без") + space + words("змін"),
        _words(stems=("залиш",)) + space + words("як") + space + words("є"),
        words("не") + space + _words(stems=("читай", "читайт", "прочитай", "розшифров")),
    )
    before = pynini.closure(SENTENCE_SPACE) | any_text + space
    after = pynini.closure(SENTENCE_SPACE) | space + any_text
    graph = before + pynini.union(*phrases) + after
    if english_locale:
        graph |= any_text + DIGIT + "," + DIGIT + any_text
    return pynini.determinize(graph.rmepsilon()).optimize()


def extend_classifier(base_token, final_abbreviation, sep, *, raw, format_locale=None,
                      identifier_extensions=False):
    """Extend token classification while retaining sentence-final handling."""
    left = pynini.closure(field("prefix", LEFT - pynini.accep("")) + pynutil.insert(" "), 0, 1)
    right = pynini.closure(pynutil.insert(" ") + field("suffix", RIGHT - pynini.accep("")), 0, 1)
    wrap = lambda body: pynutil.insert("tokens { ") + body + pynutil.insert(" }")
    def token(name, contextual=True, graph=None):
        return wrap(pynutil.add_weight(
            left + tagged(name, raw=raw, contextual=contextual, graph=graph) + right, .5))
    id_units = None
    if identifier_extensions:
        from .taggers.identifier import strong_identifier_graph
        id_units = (token("identifier", graph=strong_identifier_graph()) |
                    _identifier_context_units(raw=raw, left=left, right=right, sep=sep))
    unit = (base_token | token("measureexpr") | token("math", contextual=False) |
            _contextual_units(raw=raw, left=left, right=right, sep=sep))
    if id_units is not None:
        unit |= id_units
    # An isolated equality is mathematical. In prose, '=' requires a cue.
    operand = pynini.closure(DIGIT, 1) | pynini.project(variable().copy(), "input")
    gap = pynini.closure(HORIZONTAL, 0, 1)
    equality = LEFT + operand + gap + "=" + gap + operand + RIGHT
    standalone = pynini.compose(equality, token("math"))
    extended = delete_space + (separated_closure(unit, sep, final_abbreviation) | standalone) + delete_space
    baseline = (delete_space + pynini.closure(base_token + sep) +
                (base_token | final_abbreviation) + delete_space)
    protected = protected_sentence_domain(format_locale in ("en-GB", "en-US"))
    allowed = (pynini.closure(NEMO_CHAR) - protected).optimize()
    # Explicit copy requests and opaque labels retain the original classifier.
    result = pynini.compose(protected, baseline) | pynini.compose(allowed, extended)
    if id_units is not None:
        # Protected code/model sentences may use the identifier class, while
        # the expression grammars remain disabled on this branch.
        safe = (protected - _identifier_blocked_domain(
            format_locale in ("en-GB", "en-US"))).optimize()
        id_sentence = (delete_space + separated_closure(
            base_token | id_units, sep, final_abbreviation) + delete_space)
        result |= pynini.compose(safe, id_sentence)
    return result


def extend_verbalizer(base, *, candidates, identifier_extensions=False):
    """Consume both baseline tokens and the new expression tokens."""
    wrap = lambda body: pynutil.delete("tokens") + delete_space + pynutil.delete("{") + delete_space + body + delete_space + pynutil.delete("}")
    left = pynini.closure(read_field("prefix", LEFT - pynini.accep("")) + delete_space, 0, 1)
    right = pynini.closure(delete_space + read_field("suffix", RIGHT - pynini.accep("")), 0, 1)
    spoken = pynini.closure(NEMO_CHAR - '"', 1)
    parts = []
    for name in NAMES:
        graph = relation(name) if candidates else spoken
        verb = GraphFst(name=name, kind="verbalize", deterministic=True)
        parts.append(verb.delete_tokens(read_field("value", graph)))
    if identifier_extensions:
        from .taggers.identifier import identifier_graph
        graph = identifier_graph() if candidates else spoken
        verb = GraphFst(name="identifier", kind="verbalize", deterministic=True)
        parts.append(verb.delete_tokens(read_field("value", graph)))
    unit = base | wrap(left + pynini.union(*parts) + right)
    return delete_space + separated_closure(unit, delete_extra_space) + delete_space
