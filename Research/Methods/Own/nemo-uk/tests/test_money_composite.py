"""NEMO-05I-04A: complete monetary spans, fraction reuse and explicit units."""
import pytest
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, normalize_sentence, generate_sentence_candidates,
)


@pytest.mark.parametrize(("raw", "expected"), [
    ("50 коп.", "п’ятдесят копійок"),
    ("1 копійка", "одна копійка"),
    ("2коп.", "дві копійки"),
    ("125 коп.", "сто двадцять п’ять копійок"),
    ("−5 коп.", "мінус п’ять копійок"),
    ("150 грн 25 коп.", "сто п’ятдесят гривень двадцять п’ять копійок"),
    ("0 грн 25 коп.", "нуль гривень двадцять п’ять копійок"),
    ("150 грн 00 коп.", "сто п’ятдесят гривень нуль копійок"),
    ("150 грн 05 коп.", "сто п’ятдесят гривень п’ять копійок"),
    ("−150 грн 25 коп.", "мінус сто п’ятдесят гривень двадцять п’ять копійок"),
    ("1 250 грн 99 коп.", "тисяча двісті п’ятдесят гривень дев’яносто дев’ять копійок"),
    ("150 гривень 25 копійок", "сто п’ятдесят гривень двадцять п’ять копійок"),
    ("150 гривень", "сто п’ятдесят гривень"),
    ("1,5 гривні", "одна ціла п’ять десятих гривні"),
    ("US$150", "сто п’ятдесят доларів США"),
    ("150 доларів США", "сто п’ятдесят доларів США"),
    ("1/2 грн", "одна друга гривні"),
    ("1/3 грн", "одна третя гривні"),
    ("2½ грн", "дві цілих одна друга гривні"),
    ("USD 2½", "дві цілих одна друга долара США"),
    ("1½ долара США", "одна ціла одна друга долара США"),
    ("3/4 євро", "три четвертих євро"),
    ("½ PLN", "одна друга злотого"),
    ("−½ грн", "мінус одна друга гривні"),
    ("5–7 гривень", "п’ять гривень — сім гривень"),
    ("2 млн гривень", "два мільйони гривень"),
])
def test_complete_money(raw, expected, check_normalization):
    check_normalization("money_composite", raw, expected, lambda: normalize_sentence(raw))
    tags = classify_sentence(raw, profile="strict")
    assert "money {" in tags
    assert tags.count("tokens {") == 1
    assert [(c.text, c.cost) for c in generate_sentence_candidates(raw, profile="strict")] == [(expected, 0)]


@pytest.mark.parametrize("raw", [
    "150 грн 125 коп.", "150,25 грн 10 коп.", "150 грн −5 коп.",
    "150 грн 001 коп.", "150 грн 25 центів", "USD 150 25 коп.",
    "150 доларів США 25 коп.", "1/0 грн", "2 5/4 грн",
    "1,1234567 гривень", "01 коп.", "$150", "¥150", "$1/2",
])
def test_deferred_money(raw, check_normalization):
    check_normalization("protected_money", raw, raw, lambda: normalize_sentence(raw))
    assert "money {" not in classify_sentence(raw, profile="strict")


@pytest.mark.parametrize("raw", ["1/2 грн", "2½ грн", "150 грн 00 коп."])
def test_new_structures_not_implicitly_simplified(raw):
    strict = generate_sentence_candidates(raw, profile="strict")
    assert generate_sentence_candidates(raw, profile="simplify") == strict
    assert generate_sentence_candidates(raw, profile="expand") == strict


def test_legacy_minor_unit_isolation():
    assert normalize_sentence("50 коп.", profile="legacy") == "50 коп."
    assert normalize_sentence("50 коп.", profile="strict") == "п’ятдесят копійок"
    assert normalize_sentence("50 коп.", profile="legacy") == "50 коп."
