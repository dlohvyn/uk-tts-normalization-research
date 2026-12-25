"""Bounded repetition: 0 upper bound is an unbounded Pynini sentinel."""
import pytest
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.uk.taggers.abbreviation import initial_graph
from nemo_text_processing.text_normalization.uk.taggers.digit import digit_graph
from nemo_text_processing.text_normalization.uk.taggers.letters import alphabet_graph


@pytest.mark.parametrize(("factory", "unit", "spoken"), [
    (lambda limit: alphabet_graph("uk", limit), "А", "а"),
    (lambda limit: alphabet_graph("latin", limit), "A", "ей"),
    (digit_graph, "0", "нуль"),
])
@pytest.mark.parametrize("limit", [1, 2, 32])
def test_repetition_bound(factory, unit, spoken, limit):
    graph = factory(limit)
    for count in {1, limit}:
        assert rewrite.one_top_rewrite(unit * count, graph) == " ".join([spoken] * count)
    for raw in ("", unit * (limit + 1)):
        with pytest.raises(rewrite.Error):
            rewrite.one_top_rewrite(raw, graph)


def test_all_ukrainian_single_initials():
    graph = initial_graph()
    alphabet = "АБВГҐДЕЄЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯ"
    for letter in alphabet:
        assert rewrite.one_top_rewrite(letter + ".", graph)
        with pytest.raises(rewrite.Error):
            rewrite.one_top_rewrite(letter + letter + ".", graph)


@pytest.mark.parametrize("raw", [".", "Т", "ТГ.", "Т Г.", "Т..", "T.", "т."])
def test_initial_boundary(raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, initial_graph())
