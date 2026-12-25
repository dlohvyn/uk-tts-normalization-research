"""Ordinal and fraction morphology, class integration and boundary regressions."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.taggers.ordinal import (
    ordinal_graph, written_ordinal_graph,
)
from nemo_text_processing.text_normalization.uk.taggers.fraction import fraction_graph
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates,
)


@lru_cache(maxsize=None)
def ordinal(form):
    return ordinal_graph(form)


@pytest.fixture(scope="module")
def written():
    return written_ordinal_graph()


@pytest.fixture(scope="module")
def fraction():
    return fraction_graph()


@pytest.fixture(scope="module")
def normalizer():
    return Normalizer(input_case="cased", lang="uk", deterministic=True, post_process=False)


@pytest.mark.parametrize(("raw", "form", "spoken"), [
    ("1", "m_nom", "перший"), ("2", "f_nom", "друга"),
    ("3", "n_nom", "третє"), ("3", "m_gen", "третього"),
    ("3", "f_gen", "третьої"), ("3", "pl_gen", "третіх"),
    ("13", "f_nom", "тринадцята"), ("20", "m_nom", "двадцятий"),
    ("23", "m_dat", "двадцять третьому"), ("40", "f_nom", "сорокова"),
    ("90", "m_gen", "дев’яностого"), ("100", "m_nom", "сотий"),
    ("200", "m_nom", "двохсотий"), ("305", "f_nom", "триста п’ята"),
    ("421", "m_gen", "чотириста двадцять першого"),
    ("1000", "m_nom", "тисячний"), ("2000", "f_nom", "двохтисячна"),
    ("2001", "m_gen", "дві тисячі першого"),
    ("2026", "m_loc", "дві тисячі двадцять шостому"),
    ("9999", "pl_gen", "дев’ять тисяч дев’ятсот дев’яносто дев’ятих"),
])
def test_explicit_ordinal(raw, form, spoken, check_normalization):
    check_normalization("ordinal_" + form, raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, ordinal(form)))


@pytest.mark.parametrize(("raw", "spoken"), [
    ("1-й", "перший"), ("1-ша", "перша"), ("2-га", "друга"),
    ("3-тя", "третя"), ("3-тє", "третє"), ("3-го", "третього"),
    ("5-та", "п’ята"), ("5-ю", "п’ятою"), ("7-ї", "сьомої"),
    ("36-му", "тридцять шостому"), ("90-ті", "дев’яності"),
    ("2026-го", "дві тисячі двадцять шостого"), ("5‑й", "п’ятий"),
    ("2‐га", "друга"), ("1000-й", "тисячний"),
])
def test_written_ordinal(raw, spoken, written, check_normalization):
    check_normalization("ordinal_written", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, written))


@pytest.mark.parametrize(("raw", "spoken"), [
    ("1/2", "одна друга"), ("1/3", "одна третя"),
    ("2/3", "дві третіх"), ("3/4", "три четвертих"),
    ("2/7", "дві сьомих"), ("5/2", "п’ять других"),
    ("9/10", "дев’ять десятих"), ("1/20", "одна двадцята"),
    ("21/100", "двадцять одна сота"),
    ("11/100", "одинадцять сотих"), ("0/5", "нуль п’ятих"),
    ("2/1000", "дві тисячних"), ("-1/3", "мінус одна третя"),
    ("+3/4", "плюс три четвертих"), ("1⁄2", "одна друга"),
    ("½", "одна друга"), ("⅔", "дві третіх"), ("−¾", "мінус три четвертих"),
])
def test_fraction(raw, spoken, fraction, check_normalization):
    check_normalization("fraction_graph", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, fraction))


@pytest.mark.parametrize(("raw", "spoken", "kind"), [
    ("5-й поверх.", "п’ятий поверх.", "ordinal"),
    ("На 36-му кілометрі.", "На тридцять шостому кілометрі.", "ordinal"),
    ("Після 7-ї години.", "Після сьомої години.", "ordinal"),
    ("У 2026-му році.", "У дві тисячі двадцять шостому році.", "ordinal"),
    ("Це (3/4).", "Це (три четвертих).", "fraction"),
    ("Маю ½ яблука.", "Маю одна друга яблука.", "fraction"),
    ("1/2 і 3,14.", "одна друга і три цілих і чотирнадцять сотих.", "fraction"),
    ("1-й і 007.", "перший і нуль нуль сім.", "ordinal"),
    ("13.12.2026", "тринадцяте грудня дві тисячі двадцять шостого року", "date"),
    ("13/12/2026", "13/12/2026", None),
    ("25-А", "25-А", None),
    ("2-х", "других", "ordinal"),
    ("1-ий", "1-ий", None),
    ("3-га", "3-га", None),
    ("1/0", "1/0", None),
    ("1/1", "1/1", None),
    ("01/2", "01/2", None),
    ("1 1/2", "1 1/2", None),
    ("1 ½", "1 ½", None),
    ("3 / 4", "3 / 4", None),
    ("3/ 4", "3/ 4", None),
    ("3 /4", "3 /4", None),
    ("10000-й", "10000-й", None),
])
def test_sentence(raw, spoken, kind, normalizer, check_normalization):
    check_normalization("ordinal_fraction_sentence", raw, spoken,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    tagged = classify_sentence(raw)
    if kind:
        assert f"{kind} {{" in tagged
    else:
        assert not any(f"{k} {{" in tagged for k in
                       ("cardinal", "digit", "decimal", "ordinal", "fraction", "date", "time", "duration"))
    actual = generate_sentence_candidates(raw)
    assert actual[0].text == spoken
    assert actual[0].cost == 0


@pytest.mark.parametrize(("raw", "expected"), [
    ("5-й", {"п’ятий", "п’ятій"}),
    ("3-й", {"третій"}),
    ("3/4", {"три четвертих"}),
    ("5-й і 1/3", {"п’ятий і одна третя", "п’ятій і одна третя"}),
])
def test_candidates(raw, expected, record_candidates):
    actual = generate_sentence_candidates(raw)
    record_candidates(raw, expected, actual, kind="ordinal_fraction_sentence")
    assert {c.text for c in actual} == expected


@pytest.mark.parametrize("raw", ["0-й", "01-й", "10000-й", "3-га", "1-ий", "1"])
def test_invalid_ordinal(raw, written):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, written)


@pytest.mark.parametrize("raw", ["1/0", "1/1", "01/2", "1/02", "1/10000", "1/2/3", "1 1/2"])
def test_invalid_fraction(raw, fraction):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, fraction)
