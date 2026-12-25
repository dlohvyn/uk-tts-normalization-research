"""Explicit durations; preserve units and precision."""
import pytest
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, normalize_sentence, generate_sentence_candidates,
)


@pytest.mark.parametrize(("raw", "expected"), [
    ("2,5 год", "дві цілих п’ять десятих години"),
    ("1,5 год", "одна ціла п’ять десятих години"),
    ("1,50 год", "одна ціла п’ятдесят сотих години"),
    ("0,00 хв", "нуль цілих нуль сотих хвилини"),
    ("1/2 години", "одна друга години"),
    ("½ год", "одна друга години"),
    ("2 ½ год", "дві цілих одна друга години"),
    ("2½ години", "дві цілих одна друга години"),
    ("2/4 години", "дві четвертих години"),
    ("2 роки", "два роки"),
    ("1,5 року", "одна ціла п’ять десятих року"),
    ("2 місяці", "два місяці"),
    ("2 тиж.", "два тижні"),
    ("1 день", "один день"),
    ("250 мс", "двісті п’ятдесят мілісекунд"),
    ("5 с 250 мс", "п’ять секунд двісті п’ятдесят мілісекунд"),
    ("2 роки 3 місяці", "два роки три місяці"),
    ("1 рік 2 міс.", "один рік два місяці"),
    ("2 тиж. 3 дн.", "два тижні три дні"),
    ("1 день 5 год", "один день п’ять годин"),
    ("2год 30хв", "дві години тридцять хвилин"),
    ("1 год 0 хв 5 с", "одна година нуль хвилин п’ять секунд"),
    ("90 хв", "дев’яносто хвилин"),
    ("5400 с", "п’ять тисяч чотириста секунд"),
    ("2 год 59 хв 59 с 999 мс", "дві години п’ятдесят дев’ять хвилин п’ятдесят дев’ять секунд дев’ятсот дев’яносто дев’ять мілісекунд"),
    ("2 yr 3 mo", "два роки три місяці"),
])
def test_duration_extended(raw, expected, check_normalization):
    check_normalization("duration_extended", raw, expected, lambda: normalize_sentence(raw))
    tags = classify_sentence(raw, profile="strict")
    assert "duration {" in tags and tags.count("tokens {") == 1
    assert [(c.text, c.cost) for c in generate_sentence_candidates(raw, profile="strict")] == [(expected, 0)]


@pytest.mark.parametrize("raw", [
    "2 год 75 хв", "1 хв 60 с", "5 с 1000 мс", "30 хв 2 год",
    "2 роки 3 роки", "1 рік −2 міс.", "1 год 30,5 хв", "2,5 год 30 хв",
    "1/0 години", "2 5/4 години", "−5 год", "1,1234567 год",
])
def test_noncanonical_duration(raw, check_normalization):
    check_normalization("protected_duration", raw, raw, lambda: normalize_sentence(raw))
    assert "duration {" not in classify_sentence(raw, profile="strict")


def test_duration_profile_isolation():
    assert normalize_sentence("2,5 год", profile="legacy") == "2,5 год"
    assert normalize_sentence("2,5 год") == "дві цілих п’ять десятих години"
    assert normalize_sentence("2,5 год", profile="legacy") == "2,5 год"


@pytest.mark.parametrize("raw", ["1,50 год", "2/4 години", "1 год 0 хв 5 с"])
def test_duration_no_implicit_simplification(raw):
    expected = generate_sentence_candidates(raw, profile="strict")
    assert generate_sentence_candidates(raw, profile="simplify") == expected
    assert generate_sentence_candidates(raw, profile="expand") == expected


def test_duration_date_time_contrast():
    assert "date {" in classify_sentence("13.12.2026", profile="strict")
    assert "time {" in classify_sentence("09:30", profile="strict")
    assert "duration {" in classify_sentence("2 години", profile="strict")
