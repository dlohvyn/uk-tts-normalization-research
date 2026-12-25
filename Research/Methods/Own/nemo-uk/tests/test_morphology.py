"""Explicit morphology; sentence baseline is intentionally unchanged."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.cardinal import (
    CASES, GENDERS, ANIMACIES, cardinal_graph,
)


@lru_cache(maxsize=None)
def graph(case, gender, animacy="inanimate"):
    return cardinal_graph(case=case, gender=gender, animacy=animacy)


@pytest.mark.parametrize(("raw", "case", "gender", "spoken"), [
    ("1", "nom", "f", "одна"),
    ("1", "nom", "n", "одне"),
    ("2", "nom", "f", "дві"),
    ("21", "nom", "f", "двадцять одна"),
    ("1001", "nom", "n", "тисяча одне"),
    ("1", "gen", "f", "однієї"),
    ("1", "gen", "n", "одного"),
    ("2", "gen", "m", "двох"),
    ("3", "dat", "m", "трьом"),
    ("4", "ins", "m", "чотирма"),
    ("7", "ins", "m", "сімома"),
    ("8", "gen", "m", "восьми"),
    ("2", "loc", "f", "двох"),
    ("0", "gen", "m", "нуля"),
    ("0", "ins", "m", "нулем"),
    ("11", "gen", "m", "одинадцяти"),
    ("21", "gen", "f", "двадцяти однієї"),
    ("22", "dat", "m", "двадцяти двом"),
    ("38", "ins", "m", "тридцятьма вісьма"),
    ("40", "loc", "m", "сорока"),
    ("90", "gen", "m", "дев’яноста"),
    ("125", "gen", "m", "ста двадцяти п’яти"),
    ("205", "ins", "m", "двомастами п’ятьма"),
    ("304", "loc", "m", "трьохстах чотирьох"),
    ("1000", "gen", "m", "тисячі"),
    ("2000", "gen", "m", "двох тисяч"),
    ("21000", "gen", "m", "двадцяти однієї тисячі"),
    ("22000", "dat", "m", "двадцяти двом тисячам"),
    ("11000", "ins", "m", "одинадцятьма тисячами"),
    ("1001", "ins", "f", "тисячею однією"),
    ("1000000", "gen", "m", "одного мільйона"),
    ("2000000", "dat", "m", "двом мільйонам"),
    ("1000000000", "ins", "m", "одним мільярдом"),
    ("1 234", "gen", "m", "тисячі двохсот тридцяти чотирьох"),
    ("-25", "gen", "m", "мінус двадцяти п’яти"),
])
def test_morphology(raw, case, gender, spoken, check_normalization):
    check_normalization(f"cardinal_{case}_{gender}", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, graph(case, gender)))


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("gender", GENDERS)
def test_feature_domain(case, gender):
    g = graph(case, gender)
    for value in ("0", "1", "2", "10", "101", "1000", "12000",
                  "1000001", "999999999999", "+1 234"):
        assert rewrite.one_top_rewrite(value, g)
    for value in ("01", "1 00", "3,14", "1000000000000"):
        with pytest.raises(rewrite.Error):
            rewrite.one_top_rewrite(value, g)


@pytest.mark.parametrize(("case", "gender"), [("voc", "m"), ("nom", "x")])
def test_invalid_features(case, gender):
    with pytest.raises(ValueError):
        cardinal_graph(case=case, gender=gender)


@pytest.mark.parametrize(("raw", "gender", "animacy", "spoken"), [
    ("1", "m", "animate", "одного"),
    ("1", "m", "inanimate", "один"),
    ("1", "f", "animate", "одну"),
    ("1", "f", "inanimate", "одну"),
    ("1", "n", "animate", "одне"),
    ("2", "f", "inanimate", "дві"),
    ("2", "f", "animate", "двох"),
    ("3", "m", "animate", "трьох"),
    ("4", "m", "animate", "чотирьох"),
    ("5", "m", "animate", "п’ять"),
    ("12", "m", "animate", "дванадцять"),
    ("21", "m", "animate", "двадцять одного"),
    ("21", "f", "animate", "двадцять одну"),
    ("22", "f", "animate", "двадцять двох"),
    ("112", "m", "animate", "сто дванадцять"),
    ("104", "m", "animate", "сто чотирьох"),
    ("1000", "m", "animate", "тисячу"),
    ("21000", "m", "animate", "двадцять одну тисячу"),
    ("22000", "m", "animate", "двадцять дві тисячі"),
    ("2002", "m", "animate", "дві тисячі двох"),
    ("1000000", "m", "animate", "один мільйон"),
    ("1 001", "f", "inanimate", "тисячу одну"),
    ("-2", "m", "animate", "мінус двох"),
])
def test_accusative(raw, gender, animacy, spoken, check_normalization):
    check_normalization(f"cardinal_acc_{gender}_{animacy}", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, graph("acc", gender, animacy)))


@pytest.mark.parametrize("gender", GENDERS)
@pytest.mark.parametrize("animacy", ANIMACIES)
def test_accusative_domain(gender, animacy):
    g = graph("acc", gender, animacy)
    for value in ("0", "1", "2", "10", "101", "1000", "12000",
                  "1000001", "999999999999", "+1 234"):
        assert rewrite.one_top_rewrite(value, g)
    for value in ("01", "1 00", "3,14", "1000000000000"):
        with pytest.raises(rewrite.Error):
            rewrite.one_top_rewrite(value, g)


def test_invalid_animacy():
    with pytest.raises(ValueError):
        cardinal_graph(case="acc", animacy="unknown")
