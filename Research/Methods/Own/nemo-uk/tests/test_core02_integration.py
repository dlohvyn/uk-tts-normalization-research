"""CORE-02 integrated numeric forms, locale routing and guard boundaries."""
import pytest
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, normalize_sentence, generate_sentence_candidates,
)


@pytest.mark.parametrize(("raw", "kind", "expected"), [
    ("1000000000000", "cardinal", "один трильйон"),
    ("1 250-й", "ordinal", "тисяча двісті п’ятдесятий"),
    ("2000000-й", "ordinal", "двохмільйонний"),
    ("35-мільйонний", "ordinal", "тридцятип’ятимільйонний"),
    ("5-й–7-й", "ordinal", "п’ятий — сьомий"),
    ("XXI століття", "date", "двадцять перше століття"),
    ("5 трлн", "cardinal", "п’ять трильйонів"),
])
def test_core02_sentence(raw, kind, expected, check_normalization):
    check_normalization("core02_sentence", raw, expected, lambda: normalize_sentence(raw))
    tag = classify_sentence(raw, profile="strict")
    assert f"{kind} {{" in tag and tag.count("tokens {") == 1


@pytest.mark.parametrize(("raw", "locale", "kind", "expected"), [
    ("1,250", "en-US", "cardinal", "тисяча двісті п’ятдесят"),
    ("12.05", "en-GB", "decimal", "дванадцять цілих і п’ять сотих"),
    ("1,250.75", "en-US", "decimal", "тисяча двісті п’ятдесят цілих і сімдесят п’ять сотих"),
    ("21st", "en-GB", "ordinal", "двадцять перший"),
    ("1,250th", "en-US", "ordinal", "тисяча двісті п’ятдесятий"),
    ("03/04/2026", "en-US", "date", "четверте березня дві тисячі двадцять шостого року"),
])
def test_core02_localized(raw, locale, kind, expected, check_normalization):
    check_normalization("core02_locale", raw, expected,
                        lambda: normalize_sentence(raw, format_locale=locale))
    assert f'{kind} {{ localized: "{raw}" }}' in classify_sentence(raw, profile="strict", format_locale=locale)


@pytest.mark.parametrize("raw", ["1,25", "1,25.7", "1.1234567", "1,250 кг",
                                 "1,250 USD", "USD 1,250", "1.5 млн", "12.5 год"])
def test_unsupported_english_compound(raw, check_normalization):
    check_normalization("core02_locale_protected", raw, raw,
                        lambda: normalize_sentence(raw, format_locale="en-US"))


def test_numeric_locale_candidates(record_candidates):
    raw = "12.050"
    actual = generate_sentence_candidates(raw, profile="strict", format_locale="en-US")
    expected = {"дванадцять цілих і п’ятдесят тисячних", "дванадцять кома нуль п’ять нуль"}
    record_candidates(raw, expected, actual, kind="core02_precision")
    assert {c.text for c in actual} == expected
    assert actual[0].cost == 0


def test_legacy_and_default_locale():
    assert normalize_sentence("1000000000000", profile="legacy") == "1000000000000"
    assert normalize_sentence("12.05") == "дванадцяте травня"
    assert normalize_sentence("12.05", format_locale="en-US") == "дванадцять цілих і п’ять сотих"
    assert normalize_sentence("12.05") == "дванадцяте травня"
    assert normalize_sentence("XXI") == "XXI"
