"""Local grammar tests: no monolithic sentence graph preparation."""
import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.lexical_extended import (
    lexical_extended_graph, spell_letters, lexical_span_candidates,
)
from nemo_text_processing.text_normalization.uk.date_routing import canonical_iso, prepare_date_tags
from nemo_text_processing.text_normalization.uk.taggers.date_extended import read_date

@pytest.mark.parametrize(("kind", "raw", "expected"), [
    ("ABBREVIATION", "т/к", "телеканал"),
    ("ABBREVIATION", "трлн", "трильйон"),
    ("ABBREVIATION", "міс.", "місяць"),
    ("ABBREVIATION", "Ш.", "ша"),
    ("ABBREVIATION", "О.", "о"),
    ("LETTERS", "АБВ", "а бе ве"),
    ("LETTERS", "ABC", "ей бі сі"),
    ("LETTERS", "МВФ", "ем ве еф"),
    ("LETTERS", "HDMI", "ейч ді ем ай"),
    ("LETTERS", "МАГАТЕ", "МАГАТЕ"),
    ("LETTERS", "ТЮГом", "ТЮГом"),
    ("LETTERS", "H&M", "ейч енд ем"),
    ("LETTERS", "AT&T", "ей ті енд ті"),
    ("SYMBOL", "¥", "знак єни або юаня"),
])
def test_local_lexicon(kind, raw, expected, check_normalization):
    check_normalization("extended_lexicon", raw, expected,
                        lambda: rewrite.one_top_rewrite(raw, lexical_extended_graph(kind)))

@pytest.mark.parametrize(("raw", "script", "expected"), [
    ("А Б В", "uk", "а бе ве"), ("ґ", "uk", "ґе"),
    ("АБВ", "uk", "а бе ве"), ("A B C", "latin", "ей бі сі"),
    ("aBc", "latin", "ей бі сі"), ("Б", "uk", "бе"),
    ("А\u00a0Б\u202fВ", "uk", "а бе ве"),
])
def test_explicit_spell(raw, script, expected, check_normalization):
    check_normalization("explicit_spell", raw, expected, lambda: spell_letters(raw, script=script))

@pytest.mark.parametrize(("raw", "script"), [
    ("", "uk"), (" А", "uk"), ("А ", "uk"), ("AБ", "uk"),
    ("AБ", "latin"), ("А-Б", "uk"), ("A"*33, "latin"),
])
def test_spelling_rejects(raw, script):
    with pytest.raises(rewrite.Error):
        spell_letters(raw, script=script)

@pytest.mark.parametrize(("raw", "expected"), [
    ("*", "зірочка"), ("/", "коса риска"), (".", "крапка"),
    ("?", "знак питання"), ("—", "тире"),
])
def test_explicit_symbol(raw, expected, check_normalization):
    check_normalization("explicit_symbol", raw, expected,
        lambda: lexical_span_candidates(raw, kind="SYMBOL", mode="READ_SYMBOL")[0].text)

def test_explicit_modes(record_candidates):
    actual = lexical_span_candidates("ЗСУ", kind="LETTERS")
    expected = {"зе ес у", "Збройні Сили України"}
    record_candidates("ЗСУ", expected, actual, kind="lexical_modes")
    assert {c.text for c in actual} == expected
    assert lexical_span_candidates("ЗСУ", kind="LETTERS", mode="EXPAND")[0].text == "Збройні Сили України"
    assert lexical_span_candidates("Ш.", kind="ABBREVIATION", mode="SPELL_LETTERS")[0].text == "ша"
    assert lexical_span_candidates("невід.", kind="ABBREVIATION", mode="KEEP")[0].text == "невід."
    with pytest.raises(rewrite.Error):
        lexical_span_candidates("невід.", kind="ABBREVIATION", mode="EXPAND")

def test_routing_is_bounded():
    assert canonical_iso("2026-03-04") == "04.03.2026"
    assert canonical_iso("prefix 2026-03-04") == "prefix 2026-03-04"
    tagged = 'tokens { name: "2026-03-04" } tokens { prefix: "(" date { value: "2026-03-04" } suffix: ")" }'
    assert prepare_date_tags(tagged) == 'tokens { name: "2026-03-04" } tokens { prefix: "(" date { value: "04.03.2026" } suffix: ")" }'

@pytest.mark.parametrize(("raw", "locale", "expected"), [
    ("2026-03-04", "uk-UA", "четверте березня дві тисячі двадцять шостого року"),
    ("2024-02-29", "en-US", "двадцять дев’яте лютого дві тисячі двадцять четвертого року"),
    ("03/04/2026", "uk-UA", "третє квітня дві тисячі двадцять шостого року"),
])
def test_explicit_date_routing(raw, locale, expected, check_normalization):
    check_normalization("date_routed", raw, expected, lambda: read_date(raw, format_locale=locale))

def test_invalid_iso():
    with pytest.raises(rewrite.Error):
        read_date("1900-02-29")


def test_non_routed_serialization_is_unchanged():
    ordinary = 'tokens { name: "text" } tokens { date { value: "04.03.2026" } }'
    assert prepare_date_tags(ordinary) == ordinary
