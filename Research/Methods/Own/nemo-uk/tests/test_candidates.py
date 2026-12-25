"""Validate unique WFST outputs and preservation of the default baseline."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.uk.candidates import (
    candidate_graph, feature_combinations, generate_cardinal_candidates,
)
from nemo_text_processing.text_normalization.uk.taggers.cardinal import cardinal_graph


@lru_cache(maxsize=None)
def feature_graph(features):
    return cardinal_graph(*features)


@pytest.mark.parametrize(("raw", "expected"), [
    ("1", {"один", "одна", "одне", "одного", "однієї", "одному",
           "одній", "одну", "одним", "однією"}),
    ("2", {"два", "дві", "двох", "двом", "двома"}),
    ("5", {"п’ять", "п’яти", "п’ятьма"}),
    ("21", {"двадцять одна", "двадцяти однієї", "двадцять одного"}),
    ("1 234", {"тисяча двісті тридцять чотири",
               "тисячі двохсот тридцяти чотирьох"}),
    ("-2", {"мінус два", "мінус двома"}),
    ("0", {"нуль", "нуля", "нулю", "нулем", "нулі"}),
    ("999999999999", {"дев’ятсот дев’яносто дев’ять мільярдів "
                      "дев’ятсот дев’яносто дев’ять мільйонів "
                      "дев’ятсот дев’яносто дев’ять тисяч "
                      "дев’ятсот дев’яносто дев’ять"}),
])
def test_candidate_coverage(raw, expected, record_candidates):
    actual = generate_cardinal_candidates(raw)
    record_candidates(raw, expected, actual)
    outputs = {c.text for c in actual}
    assert expected <= outputs
    assert len(outputs) == len(actual)
    # Complete union must agree with independently compiled feature relations.
    assert outputs == {rewrite.one_top_rewrite(raw, feature_graph(f))
                       for f in feature_combinations()}
    assert actual[0].text == rewrite.one_top_rewrite(
        raw, feature_graph(("nom", "m", "inanimate")))
    assert actual[0].cost == 0.0
    assert all(c.cost == 1.0 for c in actual[1:])
    assert actual == sorted(actual, key=lambda c: (c.cost, c.text))


@pytest.mark.parametrize("raw", ["", "01", "3,14", "1 00", "1 234 56",
                                "1000000000000", "A25", "[abc]"])
def test_unsupported(raw, record_candidates):
    actual = generate_cardinal_candidates(raw)
    record_candidates(raw, set(), actual)
    assert actual == []


@pytest.mark.parametrize("limit", [1, 2, 3, 32])
def test_limit(limit):
    all_candidates = generate_cardinal_candidates("1")
    assert generate_cardinal_candidates("1", limit) == all_candidates[:limit]


@pytest.mark.parametrize("limit", [0, -1, 1.5, True])
def test_invalid_limit(limit):
    with pytest.raises(ValueError):
        generate_cardinal_candidates("2", limit)


def test_graph_copy():
    g = candidate_graph()
    assert g.num_states() > 0
    assert candidate_graph() is not g
