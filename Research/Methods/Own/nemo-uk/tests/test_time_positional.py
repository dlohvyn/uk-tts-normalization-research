"""NEMO-05I-05B: clock forms and explicit elapsed-time interpretation."""
import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.time_extended import read_clock
from nemo_text_processing.text_normalization.uk.taggers.duration_positional import (
    read_positional_duration, positional_duration_candidates,
)
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    normalize_sentence, classify_sentence, generate_sentence_candidates,
)


@pytest.mark.parametrize(("raw", "expected"), [
    ("9:05", "дев’ята година п’ять хвилин"),
    ("0:05", "нульова година п’ять хвилин"),
    ("2:30:05", "друга година тридцять хвилин п’ять секунд"),
    ("23:59:59", "двадцять третя година п’ятдесят дев’ять хвилин п’ятдесят дев’ять секунд"),
    ("2 PM", "друга година пополудні"),
    ("9 AM", "дев’ята година до полудня"),
    ("2:30 PM", "друга година тридцять хвилин пополудні"),
    ("9:05 am", "дев’ята година п’ять хвилин до полудня"),
    ("2:30 p.m.", "друга година тридцять хвилин пополудні"),
    ("2:30:05 пп", "друга година тридцять хвилин п’ять секунд пополудні"),
    ("2:00:00 PM", "друга година нуль хвилин нуль секунд пополудні"),
    ("12:00 AM", "дванадцята година ночі нуль хвилин"),
    ("12:00 PM", "дванадцята година дня нуль хвилин"),
    ("12 AM", "дванадцята година ночі"),
    ("12 PM", "дванадцята година дня"),
    ("5 год вечора", "п’ята година вечора"),
    ("5 год ранку", "п’ята година ранку"),
    ("14:30–16:00", "чотирнадцята година тридцять хвилин — шістнадцята година нуль хвилин"),
    ("22:00–06:00", "двадцять друга година нуль хвилин — шоста година нуль хвилин"),
    ("2–5 PM", "друга година пополудні — п’ята година пополудні"),
    ("2 PM–5 PM", "друга година пополудні — п’ята година пополудні"),
    ("11 AM–2 PM", "одинадцята година до полудня — друга година пополудні"),
    ("2:30–5:45 PM", "друга година тридцять хвилин пополудні — п’ята година сорок п’ять хвилин пополудні"),
    ("14:30:05–14:35:10", "чотирнадцята година тридцять хвилин п’ять секунд — чотирнадцята година тридцять п’ять хвилин десять секунд"),
])
def test_clock_forms(raw, expected, check_normalization):
    check_normalization("clock_extended", raw, expected, lambda: normalize_sentence(raw))
    assert read_clock(raw) == expected
    tags = classify_sentence(raw, profile="strict")
    assert "time {" in tags and tags.count("tokens {") == 1
    assert [(c.text, c.cost) for c in generate_sentence_candidates(raw, profile="strict")] == [(expected, 0)]


@pytest.mark.parametrize("raw", [
    "24:00", "25:30", "12:75", "23:59:60", "9:5", "0 AM", "13 PM",
    "14:30 PM", "12:60 AM", "2:30 PM–13 PM", "2–13 PM",
    "14:30 UTC", "14:30+02:00", "14:30.125", "14:30 – 16:00",
])
def test_clock_invalid_or_deferred(raw, check_normalization):
    check_normalization("protected_clock", raw, raw, lambda: normalize_sentence(raw))
    assert "time {" not in classify_sentence(raw, profile="strict")
    with pytest.raises(rewrite.Error):
        read_clock(raw)


@pytest.mark.parametrize(("raw", "fmt", "expected"), [
    ("2:30", "HM", "дві години тридцять хвилин"),
    ("2:30", "MS", "дві хвилини тридцять секунд"),
    ("2:30:05", "HMS", "дві години тридцять хвилин п’ять секунд"),
    ("33:04:59", "HMS", "тридцять три години чотири хвилини п’ятдесят дев’ять секунд"),
    ("90:15", "MS", "дев’яносто хвилин п’ятнадцять секунд"),
    ("25:30", "HM", "двадцять п’ять годин тридцять хвилин"),
    ("02:05", "HM", "дві години п’ять хвилин"),
    ("02:00", "HM", "дві години нуль хвилин"),
    ("00:05", "MS", "нуль хвилин п’ять секунд"),
    ("01:00:05", "HMS", "одна година нуль хвилин п’ять секунд"),
    ("00:00:00", "HMS", "нуль годин нуль хвилин нуль секунд"),
    ("02:30–03:45", "HM", "дві години тридцять хвилин — три години сорок п’ять хвилин"),
    ("02:30–03:45", "MS", "дві хвилини тридцять секунд — три хвилини сорок п’ять секунд"),
])
def test_positional(raw, fmt, expected, check_normalization):
    check_normalization("duration_positional_" + fmt, raw, expected,
                        lambda: read_positional_duration(raw, duration_format=fmt))


@pytest.mark.parametrize(("raw", "fmt", "expected"), [
    ("02:00", "HM", "дві години"),
    ("00:05", "MS", "п’ять секунд"),
    ("01:00:05", "HMS", "одна година п’ять секунд"),
    ("00:00:00", "HMS", "нуль секунд"),
    ("00:00", "HM", "нуль хвилин"),
])
def test_positional_simplification(raw, fmt, expected, record_candidates):
    primary = positional_duration_candidates(raw, duration_format=fmt)
    actual = positional_duration_candidates(raw, duration_format=fmt, simplify=True)
    record_candidates(raw, {primary[0].text, expected}, actual, kind="positional_simplify")
    assert len(primary) == 1 and actual[0] == primary[0]
    assert [(c.text, c.cost) for c in actual[1:]] == [(expected, 1.0)]


@pytest.mark.parametrize(("raw", "fmt"), [
    ("12:75", "HM"), ("01:60:00", "HMS"), ("2:30", "HMS"),
    ("2:30:05", "HM"), ("2:5", "MS"), ("001:05", "HM"),
    ("-2:30", "HM"), ("1 000:05", "MS"), ("02:30–03:45:00", "HM"),
])
def test_positional_invalid(raw, fmt):
    with pytest.raises(rewrite.Error):
        read_positional_duration(raw, duration_format=fmt)


def test_interpretations_and_legacy():
    assert normalize_sentence("2:30", profile="legacy") == "2:30"
    assert normalize_sentence("2:30") == "друга година тридцять хвилин"
    assert read_positional_duration("2:30", duration_format="HM") == "дві години тридцять хвилин"
    assert read_positional_duration("2:30", duration_format="MS") == "дві хвилини тридцять секунд"
    assert "duration {" in classify_sentence("2 год 30 хв", profile="strict")
    assert "date {" in classify_sentence("04.03.2026", profile="strict")
    with pytest.raises(ValueError):
        read_positional_duration("2:30", duration_format="unknown")


def test_preserve_nonzero_and_range():
    for raw in ("02:30", "02:00–03:00"):
        assert positional_duration_candidates(raw, duration_format="HM", simplify=True) == (
            positional_duration_candidates(raw, duration_format="HM"))
    assert normalize_sentence("2:00:00 PM", profile="simplify") == normalize_sentence("2:00:00 PM")
