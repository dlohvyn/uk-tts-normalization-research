"""NEMO-05I-02: fraction boundaries and reusable DIGIT reading strategies."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    normalize_sentence, classify_sentence, generate_sentence_candidates,
)
from nemo_text_processing.text_normalization.uk.taggers.fraction_extended import (
    extended_fraction_graph, proper_pair_domain,
)
from nemo_text_processing.text_normalization.uk.taggers.digit_sequence import (
    digit_sequence_graph, grouped_digit_graph, read_digit_sequence,
)


@lru_cache(maxsize=1)
def fractions():
    return extended_fraction_graph()


FRACTIONS = [
    ("1/1", "одна перша"), ("5/5", "п’ять п’ятих"),
    ("↉", "нуль третіх"), ("4/8", "чотири восьмих"),
    ("21/2", "двадцять одна друга"),
    ("¹⁄₂", "одна друга"), ("³⁄₄", "три четвертих"),
    ("¹¹⁄₂₅", "одинадцять двадцять п’ятих"),
    ("2 1/2", "дві цілих одна друга"),
    ("1 3/4", "одна ціла три четвертих"),
    ("15 3/4", "п’ятнадцять цілих три четвертих"),
    ("21 1/2", "двадцять одна ціла одна друга"),
    ("2½", "дві цілих одна друга"),
    ("2 ½", "дві цілих одна друга"),
    ("2¹⁄₂", "дві цілих одна друга"),
    ("2\u00a01/2", "дві цілих одна друга"),
    ("2\u202f1⁄2", "дві цілих одна друга"),
    ("2\u20601⁄2", "дві цілих одна друга"),
    ("2\u2060¹⁄₂", "дві цілих одна друга"),
    ("−2½", "мінус дві цілих одна друга"),
    ("+2 1/2", "плюс дві цілих одна друга"),
    ("-0/5", "мінус нуль п’ятих"),
]


@pytest.mark.parametrize(("raw", "expected"), FRACTIONS)
def test_fraction_forms(raw, expected, check_normalization):
    check_normalization("extended_fraction", raw, expected,
                        lambda: rewrite.one_top_rewrite(raw, fractions()))
    assert normalize_sentence(raw) == expected
    assert "fraction {" in classify_sentence(raw, profile="strict")


@pytest.mark.parametrize("raw", [
    "1/0", "2 0/4", "2 5/4", "2 4/4", "0 1/2", "2↉", "01½",
    "2 01/2", "2 1/1000", "1 / 2", "2  1/2", "2 1/02",
    "2 ¹⁄₀", "2 1∕2",
])
def test_invalid_fraction(raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, fractions())


@pytest.mark.parametrize("raw", [
    "2 5/4", "2 4/4", "0 1/2", "2 0/4", "2↉", "2  1/2",
    "2 5/4 кг", "2 1/1000 кг",
    "2\u20601/0 кг",
])
def test_invalid_or_deferred_preserved(raw, check_normalization):
    check_normalization("protected_fraction", raw, raw, lambda: normalize_sentence(raw))


@pytest.mark.parametrize(("raw", "expected"), [
    ("2½ кг", "дві цілих одна друга кілограма"),
    ("2 1/2 кг", "дві цілих одна друга кілограма"),
    ("2¹⁄₂ л", "дві цілих одна друга літра"),
    ("↉ л", "нуль третіх літра"),
])
def test_measure_reuse(raw, expected, record_candidates):
    actual = generate_sentence_candidates(raw, profile="strict")
    record_candidates(raw, {expected}, actual, kind="extended_fraction_measure")
    assert [(c.text, c.cost) for c in actual] == [(expected, 0)]
    assert "measure {" in classify_sentence(raw, profile="strict")


def test_legacy_isolation():
    assert normalize_sentence("2 1/2", profile="legacy") == "2 1/2"
    assert normalize_sentence("2 1/2", profile="strict") == "дві цілих одна друга"
    assert normalize_sentence("2 1/2 кг", profile="legacy") == "2 1/2 кг"
    assert normalize_sentence("2 1/2", profile="legacy") == "2 1/2"


@pytest.mark.parametrize(("n", "d"), [
    (1, 2), (2, 1), (9, 10), (10, 9), (19, 21), (21, 19),
    (109, 110), (110, 109), (998, 999), (999, 998), (999, 999),
    (0, 1), (1, 0), (1, 1000),
])
def test_proper_domain(n, d):
    raw = f"{n}/{d}"
    if 0 < n < d <= 999:
        assert rewrite.one_top_rewrite(raw, proper_pair_domain()) == raw
    else:
        with pytest.raises(rewrite.Error):
            rewrite.one_top_rewrite(raw, proper_pair_domain())


@pytest.mark.parametrize(("raw", "options", "expected"), [
    ("123", {}, "один два три"),
    ("007 012", {}, "нуль нуль сім нуль один два"),
    ("1\u00a02\u202f3", {}, "один два три"),
    ("001234", {"strategy": "FIXED_SIZE", "group_size": 2}, "нуль нуль дванадцять тридцять чотири"),
    ("001234", {"strategy": "FIXED_SIZE", "group_size": 3}, "нуль нуль один двісті тридцять чотири"),
    ("12345", {"strategy": "FIXED_SIZE", "group_size": 2}, "дванадцять тридцять чотири п’ять"),
    ("12345", {"strategy": "FIXED_SIZE", "group_size": 2, "direction": "RIGHT_TO_LEFT"}, "один двадцять три сорок п’ять"),
    ("12345", {"strategy": "FIXED_SIZE", "group_size": 3}, "сто двадцять три сорок п’ять"),
    ("12345", {"strategy": "FIXED_SIZE", "group_size": 3, "direction": "RIGHT_TO_LEFT"}, "дванадцять триста сорок п’ять"),
    ("12 345", {"strategy": "PRESERVE_INPUT"}, "дванадцять триста сорок п’ять"),
    ("015 000 105", {"strategy": "PRESERVE_INPUT"}, "нуль п’ятнадцять нуль нуль нуль сто п’ять"),
    ("123456", {"strategy": "CUSTOM", "custom_groups": [1, 2, 3]}, "один двадцять три чотириста п’ятдесят шість"),
    ("12 3456", {"strategy": "CUSTOM", "custom_groups": [3, 3]}, "сто двадцять три чотириста п’ятдесят шість"),
    ("0", {"strategy": "FIXED_SIZE", "group_size": 1}, "нуль"),
    ("12  34", {"strategy": "PRESERVE_INPUT"}, "дванадцять тридцять чотири"),
])
def test_digit_readings(raw, options, expected, check_normalization):
    check_normalization("digit_sequence", raw, expected,
                        lambda: read_digit_sequence(raw, **options))


@pytest.mark.parametrize(("raw", "options"), [
    ("", {}), (" 123", {}), ("123 ", {}), ("12-34", {}), ("+123", {}),
    ("12.34", {}), ("0" * 33, {}), ("0 " * 32 + "0", {}),
    ("1234", {"strategy": "PRESERVE_INPUT"}),
    ("123", {"strategy": "CUSTOM", "custom_groups": [1, 1]}),
    ("123", {"strategy": "CUSTOM", "custom_groups": [2, 2]}),
])
def test_digit_domain(raw, options):
    with pytest.raises(rewrite.Error):
        read_digit_sequence(raw, **options)


@pytest.mark.parametrize("options", [
    {"group_size": 2},
    {"strategy": "FIXED_SIZE", "group_size": 0},
    {"strategy": "FIXED_SIZE", "group_size": True},
    {"strategy": "FIXED_SIZE", "group_size": 4},
    {"strategy": "CUSTOM", "custom_groups": [0, 3]},
    {"strategy": "CUSTOM", "custom_groups": [True, 2]},
    {"strategy": "PRESERVE_INPUT", "group_size": 2},
])
def test_invalid_group_policy(options):
    with pytest.raises(ValueError):
        read_digit_sequence("123", **options)


def test_digit_classification_not_overridden():
    assert normalize_sentence("123") == "сто двадцять три"
    assert read_digit_sequence("123") == "один два три"
