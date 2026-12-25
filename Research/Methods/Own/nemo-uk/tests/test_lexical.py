"""NEMO-05G: lexical relations, boundaries, ambiguity and protection."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.taggers.abbreviation import (
    abbreviation_graph, initial_graph,
)
from nemo_text_processing.text_normalization.uk.taggers.letters import (
    alphabet_graph, letters_graph,
)
from nemo_text_processing.text_normalization.uk.taggers.symbol import symbol_graph
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates,
)


@lru_cache(maxsize=None)
def graph(kind):
    return {"abbreviation": abbreviation_graph, "letters": letters_graph,
            "symbol": symbol_graph, "alphabet_uk": lambda: alphabet_graph("uk"),
            "alphabet_latin": lambda: alphabet_graph("latin"),
            "initial": initial_graph}[kind]()


@pytest.fixture(scope="module")
def normalizer():
    return Normalizer(input_case="cased", lang="uk", deterministic=True, post_process=False)


@pytest.mark.parametrize(("kind", "raw", "spoken"), [
    ("abbreviation", "обл.", "область"), ("abbreviation", "в. о.", "виконувач обов’язків"),
    ("abbreviation", "т. д.", "так далі"), ("abbreviation", "вид-во", "видавництво"),
    ("abbreviation", "півд.-зах.", "південно-західний"),
    ("abbreviation", "а/с", "абонентська скринька"),
    ("abbreviation", "грн", "гривня"), ("abbreviation", "Т.", "те"),
    ("letters", "ЗСУ", "зе ес у"), ("letters", "НБУ", "ен бе у"),
    ("letters", "USB", "ю ес бі"), ("letters", "НАТО", "НАТО"),
    ("letters", "КрАЗ", "Краз"), ("letters", "ЦУМу", "ЦУМу"),
    ("letters", "USD", "ю ес ді"),
    ("alphabet_uk", "АБВ", "а бе ве"), ("alphabet_uk", "ҐЇЩ", "ґе ї ща"),
    ("alphabet_latin", "ABC", "ей бі сі"), ("initial", "Ш.", "ша"),
    ("symbol", "№", "номер"), ("symbol", "§", "параграф"),
    ("symbol", "§§", "параграфи"), ("symbol", "₴", "знак гривні"),
    ("symbol", "$", "знак долара"), ("symbol", "©", "авторське право"),
    ("symbol", "%", "відсоток"), ("symbol", "&", "амперсанд"),
])
def test_lexical_graph(kind, raw, spoken, check_normalization):
    check_normalization(kind + "_graph", raw, spoken,
                        lambda: rewrite.one_top_rewrite(raw, graph(kind)))


@pytest.mark.parametrize(("raw", "spoken", "tags"), [
    ("Київська обл. відома.", "Київська область відома.", ("abbreviation",)),
    ("Київська обл.", "Київська область.", ("abbreviation",)),
    ("обл.,", "область,", ("abbreviation",)),
    ("і т. д.", "і так далі.", ("abbreviation",)),
    ("та ін. приклади", "та інші приклади", ("abbreviation",)),
    ("в. о. директора", "виконувач обов’язків директора", ("abbreviation",)),
    ("Т. Г. Шевченко", "те ге Шевченко", ("abbreviation", "abbreviation")),
    ("грн.", "гривня.", ("abbreviation",)),
    ("USB та НАТО", "ю ес бі та НАТО", ("letters", "letters")),
    ("USD", "ю ес ді", ("letters",)),
    ("№ 5", "номер п’ять", ("symbol", "cardinal")),
    ("§ 62", "параграф шістдесят два", ("symbol", "cardinal")),
    ("25%", "двадцять п’ять відсотків", ("measure",)),
    ("150 ₴", "сто п’ятдесят гривень", ("money",)),
    ("100 USD", "сто доларів", ("money",)),
    ("5 кг", "п’ять кілограмів", ("measure",)),
    ("2 год", "дві години", ("duration",)),
    ("−125", "мінус сто двадцять п’ять", ("cardinal",)),
    ("1/2", "одна друга", ("fraction",)),
    ("14:30", "чотирнадцята година тридцять хвилин", ("time",)),
])
def test_lexical_sentence(raw, spoken, tags, normalizer, check_normalization):
    check_normalization("lexical_sentence", raw, spoken,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    tagged = classify_sentence(raw)
    import re
    assert tuple(re.findall(r"tokens \{ (?:prefix: \"[^\"]+\" )?(\w+) \{", tagged)) == tags
    actual = generate_sentence_candidates(raw)
    assert actual[0].text == spoken
    assert actual[0].cost == 0


@pytest.mark.parametrize("raw", [
    "А і Б", "ABC", "XXX", "PIN-код", "H&M", "сільрада", "натовець",
    ".", "?", "—", "*", "/", "¥", "name@example.com", "Ан-225",
    "5 × 7", "5 млн", "1,5 млн", "50 коп.", "2026 р.", "XXI століття",
])
def test_unresolved_passthrough(raw, normalizer, check_normalization):
    check_normalization("lexical_unresolved", raw, raw,
                        lambda: normalizer.normalize(raw, punct_post_process=False))
    assert [(c.text, c.cost) for c in generate_sentence_candidates(raw)] == [(raw, 0)]


@pytest.mark.parametrize(("raw", "expected"), [
    ("обл.", {"область.", "області.", "обласний."}),
    ("ст. тексту", {"стаття тексту", "станція тексту", "століття тексту"}),
    ("ЗСУ", {"зе ес у", "Збройні Сили України"}),
    ("&", {"амперсанд", "і"}),
    ("§", {"параграф", "розділ"}),
])
def test_lexical_candidates(raw, expected, record_candidates):
    actual = generate_sentence_candidates(raw)
    record_candidates(raw, expected, actual, kind="lexical_sentence")
    assert {c.text for c in actual} == expected
    assert actual[0].cost == 0
    assert all(c.cost == 1 for c in actual[1:])


@pytest.mark.parametrize(("kind", "raw"), [
    ("abbreviation", "ЗСУ"), ("abbreviation", "невід."),
    ("letters", "ABC"), ("letters", "А"), ("letters", "XXI"),
    ("symbol", "."), ("symbol", "¥"), ("symbol", "25%"),
    ("alphabet_uk", "A"), ("alphabet_latin", "А"), ("initial", "ТГ."),
])
def test_lexical_invalid(kind, raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, graph(kind))
