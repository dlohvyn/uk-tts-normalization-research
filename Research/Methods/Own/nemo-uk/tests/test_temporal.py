"""Temporal domain, Gregorian validity, clock vs duration, and integration."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.taggers.date import date_graph
from nemo_text_processing.text_normalization.uk.taggers.time import time_graph
from nemo_text_processing.text_normalization.uk.taggers.duration import duration_graph
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates,
)


@lru_cache(maxsize=None)
def graph(kind):
    return {"date": date_graph, "time": time_graph, "duration": duration_graph}[kind]()


@pytest.fixture(scope="module")
def normalizer():
    return Normalizer(input_case="cased", lang="uk", deterministic=True, post_process=False)


CASES = [
    ("date", "13.12.2026", "тринадцяте грудня дві тисячі двадцять шостого року"),
    ("date", "2026-12-13", "дві тисячі двадцять шостий рік, тринадцяте грудня"),
    ("date", "1.01.2027", "перше січня дві тисячі двадцять сьомого року"),
    ("date", "01.01.2000", "перше січня двохтисячного року"),
    ("date", "29.02.2024", "двадцять дев’яте лютого дві тисячі двадцять четвертого року"),
    ("date", "2000-02-29", "двохтисячний рік, двадцять дев’яте лютого"),
    ("date", "30.04.1999", "тридцяте квітня тисяча дев’ятсот дев’яносто дев’ятого року"),
    ("time", "09:30", "дев’ята година тридцять хвилин"),
    ("time", "00:00", "нульова година нуль хвилин"),
    ("time", "01:01", "перша година одна хвилина"),
    ("time", "02:02", "друга година дві хвилини"),
    ("time", "23:59", "двадцять третя година п’ятдесят дев’ять хвилин"),
    ("time", "14:30:05", "чотирнадцята година тридцять хвилин п’ять секунд"),
    ("duration", "2 год 30 хв", "дві години тридцять хвилин"),
    ("duration", "45 хв", "сорок п’ять хвилин"),
    ("duration", "15 с", "п’ятнадцять секунд"),
    ("duration", "1 год 1 хв 1 с", "одна година одна хвилина одна секунда"),
    ("duration", "2h 3min 4s", "дві години три хвилини чотири секунди"),
    ("duration", "25 год", "двадцять п’ять годин"),
    ("duration", "90 хв", "дев’яносто хвилин"),
    ("duration", "1 000 с", "тисяча секунд"),
    ("duration", "2\u202fгод", "дві години"),
    ("duration", "0 хв", "нуль хвилин"),
]


@pytest.mark.parametrize(("kind", "raw", "spoken"), CASES)
def test_isolated(kind, raw, spoken, check_normalization):
    check_normalization(kind + "_graph", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, graph(kind)))


@pytest.mark.parametrize(("kind", "raw", "spoken"), CASES)
def test_sentence(kind, raw, spoken, normalizer, check_normalization):
    check_normalization(kind + "_sentence", raw, spoken,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    assert f"{kind} {{" in classify_sentence(raw)
    actual = generate_sentence_candidates(raw)
    assert [(c.text, c.cost) for c in actual] == [(spoken, 0.0)]


INVALID = [
    ("date", "29.02.1900"), ("date", "29.02.2025"),
    ("date", "2100-02-29"), ("date", "2026-04-31"),
    ("date", "31.06.2026"), ("date", "00.01.2026"),
    ("date", "01.13.2026"), ("date", "2026-1-01"),
    ("date", "01.01.0999"), ("date", "2026-00-01"),
    ("time", "24:00"), ("time", "12:60"), ("time", "09:05:60"),
    ("time", "9:30"), ("time", "09:5"),
    ("duration", "1,5 год"), ("duration", "1/2 год"),
    ("duration", "30 хв 2 год"), ("duration", "2 год 3 год"),
    ("duration", "01 хв"), ("duration", "1 23 с"),
    ("duration", "-5 хв"),
]


@pytest.mark.parametrize(("kind", "raw"), INVALID)
def test_invalid(kind, raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, graph(kind))


@pytest.mark.parametrize(("kind", "raw"), INVALID)
def test_invalid_preserved(kind, raw, normalizer, check_normalization):
    check_normalization("protected_temporal", raw, raw,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    assert [(c.text, c.cost) for c in generate_sentence_candidates(raw)] == [(raw, 0)]


@pytest.mark.parametrize(("raw", "expected"), [
    ("Дата: 13.12.2026.", "Дата: тринадцяте грудня дві тисячі двадцять шостого року."),
    ("Час (09:30).", "Час (дев’ята година тридцять хвилин)."),
    ("Тривалість 2 год 30 хв.", "Тривалість дві години тридцять хвилин."),
    ("Маса 2 кг і час 09:30.", "Маса два кілограми і час дев’ята година тридцять хвилин."),
    ("3/4 і 14:30", "три четвертих і чотирнадцята година тридцять хвилин"),
])
def test_context(raw, expected, normalizer, check_normalization, record_candidates):
    check_normalization("temporal_sentence", raw, expected,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    actual = generate_sentence_candidates(raw)
    record_candidates(raw, {expected}, actual, kind="temporal_sentence")
    assert [(c.text, c.cost) for c in actual] == [(expected, 0)]
