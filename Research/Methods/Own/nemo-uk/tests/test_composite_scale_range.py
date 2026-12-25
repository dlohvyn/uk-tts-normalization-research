"""NEMO-05I-03B: reuse numeric scales and ranges in complete quantities."""
import pytest
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    normalize_sentence, classify_sentence, generate_sentence_candidates,
)


@pytest.mark.parametrize(("raw", "kind", "expected"), [
    ("5–7 кг", "measure", "п’ять кілограмів — сім кілограмів"),
    ("1–2 т", "measure", "одна тонна — дві тонни"),
    ("100–150 грн", "money", "сто гривень — сто п’ятдесят гривень"),
    ("100–150 USD", "money", "сто доларів США — сто п’ятдесят доларів США"),
    ("USD 100–150", "money", "сто доларів США — сто п’ятдесят доларів США"),
    ("2–5 год", "duration", "дві години — п’ять годин"),
    ("1,5 млн грн", "money", "одна ціла п’ять десятих мільйона гривень"),
    ("2,5 млн грн", "money", "дві цілих п’ять десятих мільйона гривень"),
    ("2½ млн л", "measure", "дві цілих одна друга мільйона літрів"),
    ("½ млн т", "measure", "одна друга мільйона тонн"),
    ("−5 тис. кг", "measure", "мінус п’ять тисяч кілограмів"),
    ("2 млн с", "duration", "два мільйони секунд"),
    ("1–2,5 млн грн", "money", "один мільйон — дві цілих п’ять десятих мільйона гривень"),
    ("5–7 млн грн", "money", "п’ять мільйонів — сім мільйонів гривень"),
    ("1–2 тис. кг", "measure", "одна тисяча — дві тисячі кілограмів"),
    ("USD 2 млн", "money", "два мільйони доларів США"),
    ("1,50 млн EUR", "money", "одна ціла п’ятдесят сотих мільйона євро"),
])
def test_composite_scale_range(raw, kind, expected, check_normalization):
    check_normalization("composite_scale_range", raw, expected, lambda: normalize_sentence(raw))
    tagged = classify_sentence(raw, profile="strict")
    assert f"{kind} {{" in tagged
    assert tagged.count("tokens {") == 1
    assert [(c.text, c.cost) for c in generate_sentence_candidates(raw, profile="strict")] == [
        (expected, 0)]


@pytest.mark.parametrize("raw", [
    "1,5 млн грн", "½ млн т", "5–7 кг", "100–150 грн", "1–2,5 млн грн",
])
def test_composite_no_expansion(raw):
    strict = generate_sentence_candidates(raw, profile="strict")
    assert generate_sentence_candidates(raw, profile="expand") == strict
    assert generate_sentence_candidates(raw, profile="simplify") == strict


@pytest.mark.parametrize("raw", [
    "−5–7 кг", "$100–150", "2 млн $",
    "5 – 7 кг", "1,1234567 млн грн", "2 5/4 млн л", "2 млн %", "5 млн °C",
])
def test_deferred_composite(raw, check_normalization):
    check_normalization("protected_composite", raw, raw, lambda: normalize_sentence(raw))
