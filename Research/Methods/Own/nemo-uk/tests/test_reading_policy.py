"""NEMO-05I-01: profile isolation, exact money precision and quarantine."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.reading_policy import (
    ReadingProfile, permits, MONEY_SIMPLIFIED, MEASURE_SEPARATOR,
)
from nemo_text_processing.text_normalization.uk.taggers.money_policy import money_policy_graph
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates, normalize_sentence,
)


@lru_cache(maxsize=None)
def graph(profile, candidates=False):
    return money_policy_graph(profile, candidates)


STRICT = [
    ("1,5 грн", "одна ціла п’ять десятих гривні"),
    ("1,50 грн", "одна гривня п’ятдесят копійок"),
    ("1,500 грн", "одна ціла п’ятсот тисячних гривні"),
    ("1,00 грн", "одна гривня нуль копійок"),
    ("0,05 грн", "нуль гривень п’ять копійок"),
    ("0,125 грн", "нуль цілих сто двадцять п’ять тисячних гривні"),
    ("0,000001 грн", "нуль цілих одна мільйонна гривні"),
    ("-0,00 грн", "мінус нуль гривень нуль копійок"),
    ("−1,5 грн", "мінус одна ціла п’ять десятих гривні"),
    ("+1,500 грн", "плюс одна ціла п’ятсот тисячних гривні"),
    ("USD 1", "один долар США"),
    ("USD 1,01", "один долар США один цент"),
    ("€1,01", "один євро один цент"),
    ("1,5 EUR", "одна ціла п’ять десятих євро"),
]


@pytest.mark.parametrize(("raw", "expected"), STRICT)
def test_strict_money(raw, expected, check_normalization):
    check_normalization("money_strict_graph", raw, expected,
                        lambda: rewrite.one_top_rewrite(raw, graph("strict")))
    assert normalize_sentence(raw) == expected
    assert "money {" in classify_sentence(raw, profile="strict")


@pytest.mark.parametrize(("raw", "expected"), [
    ("1,5 грн", "одна гривня п’ятдесят копійок"),
    ("1,500 грн", "одна гривня п’ятдесят копійок"),
    ("1,500000 грн", "одна гривня п’ятдесят копійок"),
    ("1,00 грн", "одна гривня"),
    ("0,05 грн", "п’ять копійок"),
    ("−0,05 грн", "мінус п’ять копійок"),
    ("+1,500 грн", "плюс одна гривня п’ятдесят копійок"),
])
def test_simplification(raw, expected, record_candidates):
    strict = generate_sentence_candidates(raw, profile="strict")
    actual = generate_sentence_candidates(raw, profile="simplify")
    record_candidates(raw, {strict[0].text, expected}, actual, kind="policy_simplify")
    assert expected not in {c.text for c in strict}
    assert expected in {c.text for c in actual}
    assert actual[0] == strict[0]
    assert actual[0].cost == 0
    assert all(c.cost > 0 for c in actual[1:])


@pytest.mark.parametrize("raw", ["0,125 грн", "1,501 грн", "1,500001 грн"])
def test_never_round(raw):
    assert generate_sentence_candidates(raw, profile="strict") == generate_sentence_candidates(
        raw, profile="simplify")


@pytest.mark.parametrize("raw", ["$12,34", "$ 12,34", "12,34 $", "1,1234567 грн"])
def test_unresolved_money(raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, graph("strict"))
    assert normalize_sentence(raw) == raw
    assert "money {" not in classify_sentence(raw, profile="strict")


def test_measure_quarantine(record_candidates):
    raw = "2,5 кг"
    expected = "дві цілих і п’ять десятих кілограма"
    strict = generate_sentence_candidates(raw, profile="strict")
    record_candidates(raw, {expected}, strict, kind="policy_strict")
    assert [c.text for c in strict] == [expected]
    assert generate_sentence_candidates(raw, profile="simplify") == strict
    assert "два кома п’ять кілограма" in {
        c.text for c in generate_sentence_candidates(raw, profile="legacy")}
    assert "два кома п’ять" in {c.text for c in generate_sentence_candidates("2,5", profile="strict")}


def test_profile_isolation():
    raw = "1,5 грн"
    old = "одна гривня п’ятдесят копійок"
    assert normalize_sentence(raw, profile="legacy") == old
    assert normalize_sentence(raw) != old
    assert normalize_sentence(raw, profile="legacy") == old
    assert generate_sentence_candidates(raw)[0].text == old
    assert permits(ReadingProfile.LEGACY, MEASURE_SEPARATOR)
    assert not permits(ReadingProfile.STRICT, MEASURE_SEPARATOR)
    assert not permits(ReadingProfile.SIMPLIFY, MEASURE_SEPARATOR)
    assert not permits(ReadingProfile.STRICT, MONEY_SIMPLIFIED)
    assert permits(ReadingProfile.SIMPLIFY, MONEY_SIMPLIFIED)
    with pytest.raises(ValueError):
        normalize_sentence("", profile="unknown")


def test_conventional_fractional_alternative(record_candidates):
    raw = "1,50 грн"
    expected = {"одна гривня п’ятдесят копійок", "одна ціла п’ятдесят сотих гривні"}
    actual = generate_sentence_candidates(raw, profile="strict")
    record_candidates(raw, expected, actual, kind="policy_strict")
    assert {c.text for c in actual} == expected
    assert actual[0].text == "одна гривня п’ятдесят копійок"
