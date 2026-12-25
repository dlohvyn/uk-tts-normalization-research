"""Numerical class coverage, cross-class collision and precision regressions."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.taggers.digit import digit_graph
from nemo_text_processing.text_normalization.uk.taggers.decimal import decimal_graph
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates,
)


@lru_cache(maxsize=None)
def graph(kind):
    return {"digit": digit_graph, "decimal": decimal_graph}[kind]()


@pytest.fixture(scope="module")
def normalizer():
    return Normalizer(input_case="cased", lang="uk", deterministic=True,
                      post_process=False)


@pytest.mark.parametrize(("kind", "raw", "expected"), [
    ("digit", "0", "нуль"),
    ("digit", "123", "один два три"),
    ("digit", "001", "нуль нуль один"),
    ("digit", "0000", "нуль нуль нуль нуль"),
    ("digit", "907", "дев’ять нуль сім"),
    ("decimal", "1,1", "одна ціла й одна десята"),
    ("decimal", "2,2", "дві цілих і дві десятих"),
    ("decimal", "0,01", "нуль цілих і одна сота"),
    ("decimal", "0,00", "нуль цілих і нуль сотих"),
    ("decimal", "1,10", "одна ціла й десять сотих"),
    ("decimal", "1,100", "одна ціла й сто тисячних"),
    ("decimal", "11,11", "одинадцять цілих і одинадцять сотих"),
    ("decimal", "21,31", "двадцять одна ціла й тридцять одна сота"),
    ("decimal", "2,21", "дві цілих і двадцять одна сота"),
    ("decimal", "3,14", "три цілих і чотирнадцять сотих"),
    ("decimal", "-0,5", "мінус нуль цілих і п’ять десятих"),
    ("decimal", "−2,5", "мінус дві цілих і п’ять десятих"),
    ("decimal", "+1,2", "плюс одна ціла й дві десятих"),
    ("decimal", "1 001,01", "тисяча одна ціла й одна сота"),
    ("decimal", "1\u00a0001,01", "тисяча одна ціла й одна сота"),
    ("decimal", "1\u202f001,01", "тисяча одна ціла й одна сота"),
    ("decimal", "0,0001", "нуль цілих і одна десятитисячна"),
    ("decimal", "0,00001", "нуль цілих і одна стотисячна"),
    ("decimal", "0,000001", "нуль цілих і одна мільйонна"),
    ("decimal", "0,000002", "нуль цілих і дві мільйонних"),
])
def test_isolated_numeric(kind, raw, expected, check_normalization):
    check_normalization(kind + "_graph", raw, expected,
                        lambda: rewrite.one_top_rewrite(raw, graph(kind)))


@pytest.mark.parametrize(("raw", "expected", "tag"), [
    ("123", "сто двадцять три", "cardinal"),
    ("001", "нуль нуль один", "digit"),
    ("0", "нуль", "cardinal"),
    ("Код 007.", "Код нуль нуль сім.", "digit"),
    ("Це 3,14.", "Це три цілих і чотирнадцять сотих.", "decimal"),
    ("(1,1)", "(одна ціла й одна десята)", "decimal"),
    ("1 001,01", "тисяча одна ціла й одна сота", "decimal"),
    ("1\u202f001,01", "тисяча одна ціла й одна сота", "decimal"),
    ("1,2 і 3", "одна ціла й дві десятих і три", "decimal"),
    ("13.12.2026", "тринадцяте грудня дві тисячі двадцять шостого року", "date"),
    ("3.14", "3.14", None),
    ("1 23,45", "1 23,45", None),
    ("1 234,1234567", "1 234,1234567", None),
    ("001 234", "001 234", None),
    ("01,2", "01,2", None),
    ("-001", "-001", None),
    ("A001", "A001", None),
    ("3/4", "три четвертих", "fraction"),
    ("14:30", "чотирнадцята година тридцять хвилин", "time"),
    ("1,234,56", "1,234,56", None),
])
def test_sentence_policy(raw, expected, tag, normalizer, check_normalization):
    check_normalization("numeric_sentence", raw, expected,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    classified = classify_sentence(raw)
    if tag is None:
        assert not any(f"{name} {{" in classified
                       for name in ("cardinal", "digit", "decimal", "ordinal", "fraction", "date", "time", "duration"))
    else:
        assert f"{tag} {{" in classified
    actual = generate_sentence_candidates(raw)
    assert actual[0].text == expected
    assert actual[0].cost == 0


@pytest.mark.parametrize(("raw", "expected"), [
    ("3,14", {"три цілих і чотирнадцять сотих", "три кома один чотири"}),
    ("0,01", {"нуль цілих і одна сота", "нуль кома нуль один"}),
    ("1,10", {"одна ціла й десять сотих", "один кома один нуль"}),
    ("Це (2,5).", {"Це (дві цілих і п’ять десятих).", "Це (два кома п’ять)."}),
    ("Код 007.", {"Код нуль нуль сім."}),
    ("007 і 1,1", {"нуль нуль сім і одна ціла й одна десята",
                   "нуль нуль сім і один кома один"}),
])
def test_numeric_candidates(raw, expected, record_candidates):
    actual = generate_sentence_candidates(raw)
    record_candidates(raw, expected, actual, kind="numeric_sentence")
    assert {c.text for c in actual} == expected
    assert actual[0].cost == 0
    assert all(c.cost == 1 for c in actual[1:])


@pytest.mark.parametrize(("kind", "raw"), [
    ("digit", ""), ("digit", "-1"), ("digit", "1 2"),
    ("digit", "0" * 33), ("decimal", "3.14"), ("decimal", ",5"),
    ("decimal", "01,2"), ("decimal", "1,1234567"),
    ("decimal", "1 23,45"), ("decimal", "1,2,3"),
])
def test_invalid_numeric(kind, raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, graph(kind))
