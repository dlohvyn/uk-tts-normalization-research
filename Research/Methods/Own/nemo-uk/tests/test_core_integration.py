"""Consolidated strict sentence integration; shared profile verbalizer."""
import pytest
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    normalize_sentence, classify_sentence, generate_sentence_candidates,
)

@pytest.mark.parametrize(("raw", "expected"), [
    ("2026-03-04", "четверте березня дві тисячі двадцять шостого року"),
    ("2024-02-29", "двадцять дев’яте лютого дві тисячі двадцять четвертого року"),
    ("Дата: 2026-03-04.", "Дата: четверте березня дві тисячі двадцять шостого року."),
    ("1900-02-29", "1900-02-29"),
    ("XXI століття", "двадцять перше століття"),
    ("Ш. Шевченко", "ша Шевченко"),
    ("т/к мовить", "телеканал мовить"),
    ("H&M", "ейч енд ем"),
    ("AT&T", "ей ті енд ті"),
    ("USB та HDMI", "ю ес бі та ейч ді ем ай"),
    ("АБВ", "а бе ве"),
    ("ABC", "ей бі сі"),
    ("¥", "знак єни або юаня"),
    ("2 кг", "два кілограми"),
    ("220 В", "двісті двадцять вольтів"),
    ("150 грн", "сто п’ятдесят гривень"),
    ("і т. д.", "і так далі."),
    ("5 × 7", "5 × 7"),
    ("PIN-код", "PIN-код"),
    ("*", "*"), ("/", "/"), (".", "."),
])
def test_consolidated_sentence(raw, expected, check_normalization):
    check_normalization("consolidated_strict", raw, expected, lambda: normalize_sentence(raw))

@pytest.mark.parametrize(("raw", "locale", "expected"), [
    ("03/04/2026", "en-GB", "третє квітня дві тисячі двадцять шостого року"),
    ("03/04/2026", "en-US", "четверте березня дві тисячі двадцять шостого року"),
    ("03/04/2026", "uk-UA", "третє квітня дві тисячі двадцять шостого року"),
    ("Дата: Mar 4, 2026.", "en-US", "Дата: четверте березня дві тисячі двадцять шостого року."),
    ("4th March 2026", "en-GB", "четверте березня дві тисячі двадцять шостого року"),
    ("March 2026", "en-US", "березень дві тисячі двадцять шостого року"),
    ("3/4", "en-US", "три четвертих"),
    ("31 April 2026", "en-GB", "31 April 2026"),
    ("2/29/1900", "en-US", "2/29/1900"),
    ("2026-03-04", "en-US", "четверте березня дві тисячі двадцять шостого року"),
])
def test_format_locale(raw, locale, expected, check_normalization):
    check_normalization("sentence_date_locale", raw, expected,
                        lambda: normalize_sentence(raw, format_locale=locale))

def test_raw_localized_tag():
    tag = classify_sentence("03/04/2026", profile="strict", format_locale="en-US")
    assert 'date { localized: "03/04/2026" }' in tag
    assert "03/04/2026" == normalize_sentence("03/04/2026")
    assert 'date { value: "2026-03-04" }' in classify_sentence("2026-03-04", profile="strict")
    assert normalize_sentence("2026-03-04", profile="legacy") == (
        "дві тисячі двадцять шостий рік, четверте березня")

def test_format_locale_validation():
    for locale in ("unknown", "en"):
        with pytest.raises(ValueError):
            normalize_sentence("1", format_locale=locale)
    with pytest.raises(ValueError):
        normalize_sentence("1", profile="legacy", format_locale="en-US")

def test_lexical_boundaries(record_candidates):
    assert classify_sentence("H&M", profile="strict").count("letters {") == 1
    assert classify_sentence("Ш. О. Шевченко", profile="strict").count("abbreviation {") == 2
    assert classify_sentence("220 В", profile="strict").count("measure {") == 1
    actual = generate_sentence_candidates("т/к мовить", profile="strict")
    expected = {"телеканал мовить", "телекомпанія мовить"}
    record_candidates("т/к мовить", expected, actual, kind="lexical_extended")
    assert {c.text for c in actual} == expected
