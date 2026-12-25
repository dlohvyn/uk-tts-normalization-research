"""Sentence candidate generation must not alter classification or passthrough."""
from itertools import product

import pytest
from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.candidates import generate_cardinal_candidates
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates,
)


@pytest.fixture(scope="module")
def baseline():
    return Normalizer(input_case="cased", lang="uk", deterministic=True,
                      post_process=False)


@pytest.mark.parametrize(("raw", "expected"), [
    ("Я маю 2 книжки.", {"Я маю два книжки.", "Я маю дві книжки."}),
    ("У мене немає 2 книжок.", {"У мене немає двох книжок."}),
    ("Розмовляв з 2 учнями.", {"Розмовляв з двома учнями."}),
    ("Маю 1 книжку.", {"Маю одну книжку."}),
    ("Це (25).", {"Це (двадцять п’ять).", "Це (двадцяти п’яти)."}),
    ("Це 1 500.", {"Це тисяча п’ятсот.", "Це тисячі п’ятисот."}),
    ("Було -2.", {"Було мінус два.", "Було мінус двох."}),
    ("«25»", {"«двадцять п’ять»"}),
    ("Маю 5, а він 10.", {"Маю п’ять, а він десять."}),
    ("Це 1\u00a0500.", {"Це тисяча п’ятсот."}),
    ("Це 1\u202f500.", {"Це тисяча п’ятсот."}),
])
def test_sentence_candidates(raw, expected, baseline, record_candidates):
    actual = generate_sentence_candidates(raw, 128)
    record_candidates(raw, expected, actual, kind="sentence")
    texts = {c.text for c in actual}
    assert expected <= texts
    assert raw not in texts
    assert len(texts) == len(actual)
    assert actual[0].text == baseline.normalize(raw, punct_post_process=False)
    assert actual[0].cost == 0
    assert actual == sorted(actual, key=lambda c: (c.cost, c.text))


@pytest.mark.parametrize("raw", [
    "Привіт, світе!",
    "A25", "25-А", "1 00", "1 234 56", "2 3",
    "1000000000000", '"текст"', "[abc]", "", "  ",
])
def test_passthrough(raw, baseline, record_candidates):
    expected = baseline.normalize(raw, punct_post_process=False)
    actual = generate_sentence_candidates(raw)
    record_candidates(raw, {expected}, actual, kind="sentence")
    assert [(c.text, c.cost) for c in actual] == [(expected, 0)]


def test_two_cardinals(record_candidates):
    raw = "Маю 2 книжки і 5 олівців."
    left = generate_cardinal_candidates("2")
    right = generate_cardinal_candidates("5")
    expected = {f"Маю {a.text} книжки і {b.text} олівців.": a.cost + b.cost
                for a, b in product(left, right)}
    actual = generate_sentence_candidates(raw, 128)
    record_candidates(raw, set(expected), actual, kind="sentence")
    assert {c.text: c.cost for c in actual} == expected


@pytest.mark.parametrize("limit", [1, 2, 5, 32])
def test_bounded_multiple_numbers(limit):
    raw = "1 та 2 та 3 та 4 та 5 та 6 та 7 та 8"
    actual = generate_sentence_candidates(raw, limit)
    assert len(actual) == limit
    assert len({c.text for c in actual}) == limit
    assert actual[0].cost == 0
    assert actual[0].text == "один та два та три та чотири та п’ять та шість та сім та вісім"


@pytest.mark.parametrize("limit", [0, -1, 129, True, 1.5])
def test_invalid_limit(limit):
    with pytest.raises(ValueError):
        generate_sentence_candidates("2", limit)


def test_raw_classification():
    tagged = classify_sentence("Це (1 500).")
    assert 'integer: "1 500"' in tagged
    assert 'prefix: "("' in tagged
    assert 'suffix: ")."' in tagged
    protected = classify_sentence("1 00")
    assert 'name: "1 00"' in protected
    assert "cardinal" not in protected
