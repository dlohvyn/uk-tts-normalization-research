"""NEMO-05I-05A: calendar formats, validity and explicit format locale."""
import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.date_extended import read_date
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, normalize_sentence, generate_sentence_candidates,
)


@pytest.mark.parametrize(("raw", "expected"), [
    ("4.3.2026", "четверте березня дві тисячі двадцять шостого року"),
    ("04.03.26", "четверте березня двадцять шостого року"),
    ("01.01", "перше січня"),
    ("02.03", "друге березня"),
    ("21.08", "двадцять перше серпня"),
    ("31.12", "тридцять перше грудня"),
    ("29.02", "двадцять дев’яте лютого"),
    ("03.2026", "березень дві тисячі двадцять шостого року"),
    ("березень 2026", "березень дві тисячі двадцять шостого року"),
    ("4 березня", "четверте березня"),
    ("4 бер.", "четверте березня"),
    ("4 березня 2026 року", "четверте березня дві тисячі двадцять шостого року"),
    ("4 бер. 2026 р.", "четверте березня дві тисячі двадцять шостого року"),
    ("29 лютого 2024 року", "двадцять дев’яте лютого дві тисячі двадцять четвертого року"),
    ("29 лют. 24 р.", "двадцять дев’яте лютого двадцять четвертого року"),
    ("1900 р.", "тисяча дев’ятисотий рік"),
    ("2000 р.", "двохтисячний рік"),
    ("2001 р.", "дві тисячі перший рік"),
    ("2026 р.", "дві тисячі двадцять шостий рік"),
    ("2026 році", "дві тисячі двадцять шостому році"),
])
def test_extended_date(raw, expected, check_normalization):
    check_normalization("date_extended", raw, expected, lambda: normalize_sentence(raw))
    tags = classify_sentence(raw, profile="strict")
    assert "date {" in tags and tags.count("tokens {") == 1
    assert generate_sentence_candidates(raw, profile="strict")[0].text == expected


@pytest.mark.parametrize(("raw", "locale", "expected"), [
    ("03/04/2026", "en-GB", "третє квітня дві тисячі двадцять шостого року"),
    ("03/04/2026", "en-US", "четверте березня дві тисячі двадцять шостого року"),
    ("3/4/26", "en-US", "четверте березня двадцять шостого року"),
    ("29/02/2024", "en-GB", "двадцять дев’яте лютого дві тисячі двадцять четвертого року"),
    ("2/29/2024", "en-US", "двадцять дев’яте лютого дві тисячі двадцять четвертого року"),
    ("4th March 2026", "en-GB", "четверте березня дві тисячі двадцять шостого року"),
    ("Mar 4, 2026", "en-US", "четверте березня дві тисячі двадцять шостого року"),
    ("March 2026", "en-US", "березень дві тисячі двадцять шостого року"),
    ("21 August", "en-GB", "двадцять перше серпня"),
    ("August 21st", "en-US", "двадцять перше серпня"),
    ("2026 рік", "uk-UA", "дві тисячі двадцять шостий рік"),
    ("2026 року", "uk-UA", "дві тисячі двадцять шостого року"),
])
def test_explicit_locale(raw, locale, expected, check_normalization):
    check_normalization("date_explicit_" + locale, raw, expected,
                        lambda: read_date(raw, format_locale=locale))


@pytest.mark.parametrize("raw", ["31 квітня", "31 квітня 2026 року", "29 лютого 2025 року",
                                "29 лют. 25 р.", "31.04", "29.02.2025", "29.02.1900",
                                "04.03.00", "03/04/2026"])
def test_unresolved_or_invalid(raw, check_normalization):
    check_normalization("protected_date", raw, raw, lambda: normalize_sentence(raw))
    assert "date {" not in classify_sentence(raw, profile="strict")


@pytest.mark.parametrize(("raw", "locale"), [
    ("29/02/2025", "en-GB"), ("2/29/1900", "en-US"), ("13/4/2026", "en-US"),
    ("4th March 2026", "en-US"), ("March 4, 2026", "en-GB"),
    ("11st March", "en-GB"), ("31st April", "en-GB"),
    ("31/04/2026", "uk-UA"),
])
def test_explicit_invalid(raw, locale):
    with pytest.raises(rewrite.Error):
        read_date(raw, format_locale=locale)


def test_class_boundaries_and_legacy():
    assert "fraction {" in classify_sentence("3/4", profile="strict")
    assert "duration {" in classify_sentence("2 роки", profile="strict")
    assert "cardinal {" in classify_sentence("2026", profile="strict")
    assert normalize_sentence("4 березня", profile="legacy") == "чотири березня"
    tags = classify_sentence("04.03.2026 14:30", profile="strict")
    assert "date {" in tags and "time {" in tags and tags.count("tokens {") == 2
    assert normalize_sentence("2026-12-13") == "тринадцяте грудня дві тисячі двадцять шостого року"
    with pytest.raises(ValueError):
        read_date("4.3.2026", format_locale="unknown")
