"""MONEY/MEASURE: agreement, precision, aliases and class boundaries."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates,
)
from nemo_text_processing.text_normalization.uk.taggers.measure import measure_graph
from nemo_text_processing.text_normalization.uk.taggers.money import money_graph


@lru_cache(maxsize=None)
def graph(kind):
    return {"measure": measure_graph, "money": money_graph}[kind]()


@pytest.fixture(scope="module")
def normalizer():
    return Normalizer(input_case="cased", lang="uk", deterministic=True,
                      post_process=False)


@pytest.mark.parametrize(("kind", "raw", "spoken"), [
    ("measure", "1 кг", "один кілограм"),
    ("measure", "2 кг", "два кілограми"),
    ("measure", "5 кг", "п’ять кілограмів"),
    ("measure", "11 кг", "одинадцять кілограмів"),
    ("measure", "21 кг", "двадцять один кілограм"),
    ("measure", "24kg", "двадцять чотири кілограми"),
    ("measure", "0 кг", "нуль кілограмів"),
    ("measure", "2 т", "дві тонни"),
    ("measure", "21 т", "двадцять одна тонна"),
    ("measure", "1 000 кг", "тисяча кілограмів"),
    ("measure", "1 001 кг", "тисяча один кілограм"),
    ("measure", "2,5 кг", "дві цілих і п’ять десятих кілограма"),
    ("measure", "1,00 кг", "одна ціла й нуль сотих кілограма"),
    ("measure", "0,01 л", "нуль цілих і одна сота літра"),
    ("measure", "1/2 кг", "одна друга кілограма"),
    ("measure", "½ л", "одна друга літра"),
    ("measure", "25%", "двадцять п’ять відсотків"),
    ("measure", "-5 °C", "мінус п’ять градусів Цельсія"),
    ("measure", "2 м²", "два квадратні метри"),
    ("measure", "5 м³", "п’ять кубічних метрів"),
    ("measure", "3\u00a0см", "три сантиметри"),
    ("measure", "4\u202fмл", "чотири мілілітри"),
    ("money", "1 грн", "одна гривня"),
    ("money", "2 грн", "дві гривні"),
    ("money", "5 грн", "п’ять гривень"),
    ("money", "11 грн", "одинадцять гривень"),
    ("money", "21 грн", "двадцять одна гривня"),
    ("money", "₴1 001", "тисяча одна гривня"),
    ("money", "1,01 грн", "одна гривня одна копійка"),
    ("money", "2,02 UAH", "дві гривні дві копійки"),
    ("money", "5,05 грн", "п’ять гривень п’ять копійок"),
    ("money", "5,5 грн", "п’ять гривень п’ятдесят копійок"),
    ("money", "5,00 грн", "п’ять гривень нуль копійок"),
    ("money", "0,21 грн", "нуль гривень двадцять одна копійка"),
    ("money", "$12,34", "дванадцять доларів тридцять чотири центи"),
    ("money", "USD 1", "один долар"),
    ("money", "€1,01", "одне євро один цент"),
    ("money", "2 EUR", "два євро"),
    ("money", "21 PLN", "двадцять один злотий"),
    ("money", "5zł", "п’ять злотих"),
    ("money", "-2,50 грн", "мінус дві гривні п’ятдесят копійок"),
    ("money", "1\u202f234,50 UAH", "тисяча двісті тридцять чотири гривні п’ятдесят копійок"),
])
def test_quantities(kind, raw, spoken, check_normalization):
    check_normalization(kind + "_graph", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, graph(kind)))


@pytest.mark.parametrize(("raw", "spoken", "kind"), [
    ("Маса 2,5 кг.", "Маса дві цілих і п’ять десятих кілограма.", "measure"),
    ("Це (5 кг).", "Це (п’ять кілограмів).", "measure"),
    ("Ціна 25 грн.", "Ціна двадцять п’ять гривень.", "money"),
    ("Це $5,05.", "Це п’ять доларів п’ять центів.", "money"),
    ("Маю 2 кг і 5 грн.", "Маю два кілограми і п’ять гривень.", "measure"),
    ("Знижка 25%.", "Знижка двадцять п’ять відсотків.", "measure"),
    ("1 23 кг", "1 23 кг", None),
    ("1 23,45 кг", "1 23,45 кг", None),
    ("1 234,1234567 кг", "1 234,1234567 кг", None),
    ("1 1/2 кг", "1 1/2 кг", None),
    ("3 / 4 кг", "3 / 4 кг", None),
    ("1,123 грн", "1,123 грн", None),
    ("$1 23", "$1 23", None),
    ("USD 1,123", "USD 1,123", None),
    ("001 кг", "001 кг", None),
    ("1000000000000 грн", "1000000000000 грн", None),
])
def test_sentence_quantities(raw, spoken, kind, normalizer, check_normalization):
    check_normalization("quantity_sentence", raw, spoken,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    tagged = classify_sentence(raw)
    if kind is None:
        assert not any(f"{name} {{" in tagged for name in
                       ("cardinal", "digit", "decimal", "fraction", "measure", "money"))
    else:
        assert f"{kind} {{" in tagged
    actual = generate_sentence_candidates(raw)
    assert actual[0].text == spoken
    assert actual[0].cost == 0
    if kind is None:
        assert len(actual) == 1


@pytest.mark.parametrize(("raw", "expected"), [
    ("2,5 кг", {"дві цілих і п’ять десятих кілограма", "два кома п’ять кілограма"}),
    ("½ л", {"одна друга літра"}),
    ("1,05 грн", {"одна гривня п’ять копійок"}),
    ("5 кг і 2 грн", {"п’ять кілограмів і дві гривні"}),
])
def test_quantity_candidates(raw, expected, record_candidates):
    actual = generate_sentence_candidates(raw)
    record_candidates(raw, expected, actual, kind="quantity_sentence")
    assert {c.text for c in actual} == expected


@pytest.mark.parametrize(("kind", "raw"), [
    ("measure", "кг"), ("measure", "001 кг"), ("measure", "1 23 кг"),
    ("measure", "5 кг/м"), ("measure", "3.14 кг"), ("measure", "5,1234567 кг"),
    ("money", "грн"), ("money", "1,123 грн"), ("money", "USD 01"),
    ("money", "$1.25"), ("money", "1 23 грн"), ("money", "$5 USD"),
])
def test_invalid_quantity(kind, raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, graph(kind))
