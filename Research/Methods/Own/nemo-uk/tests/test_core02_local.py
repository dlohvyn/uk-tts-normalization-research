"""CORE-02 isolated numeric grammars and explicit interpretation."""
import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.cardinal_extended import extended_cardinal_graph
from nemo_text_processing.text_normalization.uk.taggers.ordinal_extended import (
    extended_written_ordinal_graph, extended_ordinal_graph, explicit_ordinal_range_graph,
)
from nemo_text_processing.text_normalization.uk.taggers.number_formats import read_number


@pytest.mark.parametrize(("raw", "expected"), [
    ("1000000000000", "один трильйон"),
    ("2000000000000", "два трильйони"),
    ("5000000000000", "п’ять трильйонів"),
    ("21000000000000", "двадцять один трильйон"),
    ("1000000000001", "один трильйон один"),
    ("1001000001000", "один трильйон один мільярд тисяча"),
    ("−1\u00a0000\u00a0000\u00a0000\u00a0000", "мінус один трильйон"),
    ("999999999999999", "дев’ятсот дев’яносто дев’ять трильйонів дев’ятсот дев’яносто дев’ять мільярдів дев’ятсот дев’яносто дев’ять мільйонів дев’ятсот дев’яносто дев’ять тисяч дев’ятсот дев’яносто дев’ять"),
])
def test_large_cardinal(raw, expected, check_normalization):
    check_normalization("large_cardinal", raw, expected,
                        lambda: rewrite.one_top_rewrite(raw, extended_cardinal_graph()))


def test_large_cardinal_case():
    assert rewrite.one_top_rewrite("2000000000000", extended_cardinal_graph("gen")) == "двох трильйонів"


@pytest.mark.parametrize(("raw", "expected"), [
    ("1 250-й", "тисяча двісті п’ятдесятий"),
    ("1\u00a0250-й", "тисяча двісті п’ятдесятий"),
    ("10000-й", "десятитисячний"),
    ("1000000-й", "мільйонний"),
    ("2000000-й", "двохмільйонний"),
    ("35000000-й", "тридцятип’ятимільйонний"),
    ("1000000000-й", "мільярдний"),
    ("2000001-й", "два мільйони перший"),
    ("1001000-й", "один мільйон тисячний"),
    ("3-тисячний", "трьохтисячний"),
    ("35-мільйонний", "тридцятип’ятимільйонний"),
    ("4-мільярдний", "чотирьохмільярдний"),
    ("3-тисячного", "трьохтисячного"),
    ("5-й–7-й", "п’ятий — сьомий"),
])
def test_extended_ordinals(raw, expected, check_normalization):
    check_normalization("extended_ordinal", raw, expected,
                        lambda: rewrite.one_top_rewrite(raw, extended_written_ordinal_graph()))


@pytest.mark.parametrize(("raw", "kind", "locale", "form", "roman", "expected"), [
    ("1,250", "cardinal", "en-US", "m_nom", False, "тисяча двісті п’ятдесят"),
    ("−1,000,000", "cardinal", "en-GB", "m_nom", False, "мінус один мільйон"),
    ("12.05", "decimal", "en-US", "m_nom", False, "дванадцять цілих і п’ять сотих"),
    ("1,250.750", "decimal", "en-GB", "m_nom", False, "тисяча двісті п’ятдесят цілих і сімсот п’ятдесят тисячних"),
    ("21st", "ordinal", "en-US", "m_nom", False, "двадцять перший"),
    ("22nd", "ordinal", "en-GB", "f_nom", False, "двадцять друга"),
    ("23rd", "ordinal", "en-US", "n_nom", False, "двадцять третє"),
    ("111th", "ordinal", "en-US", "m_nom", False, "сто одинадцятий"),
    ("112th", "ordinal", "en-US", "m_nom", False, "сто дванадцятий"),
    ("113th", "ordinal", "en-US", "m_nom", False, "сто тринадцятий"),
    ("1,250th", "ordinal", "en-GB", "m_nom", False, "тисяча двісті п’ятдесятий"),
    ("XXI", "ordinal", "uk-UA", "m_loc", True, "двадцять першому"),
    ("XXI", "cardinal", "uk-UA", "m_nom", True, "двадцять один"),
])
def test_explicit_number_formats(raw, kind, locale, form, roman, expected, check_normalization):
    check_normalization("explicit_number_" + kind, raw, expected,
        lambda: read_number(raw, kind=kind, format_locale=locale, form=form, roman=roman))


@pytest.mark.parametrize(("raw", "kind", "locale"), [
    ("1,25", "cardinal", "en-US"), ("1,25.7", "decimal", "en-GB"),
    ("12,05", "decimal", "en-US"), ("1.1234567", "decimal", "en-US"),
    ("11st", "ordinal", "en-US"), ("12nd", "ordinal", "en-GB"),
    ("13rd", "ordinal", "en-US"), ("21th", "ordinal", "en-GB"),
    ("01st", "ordinal", "en-US"), ("0th", "ordinal", "en-US"),
    ("1000000000000000", "cardinal", "uk-UA"),
])
def test_explicit_invalid(raw, kind, locale):
    with pytest.raises(rewrite.Error):
        read_number(raw, kind=kind, format_locale=locale)


def test_explicit_roman_range():
    assert rewrite.one_top_rewrite("XVI–XVIII", explicit_ordinal_range_graph("m_loc", roman=True)) == (
        "шістнадцятому — вісімнадцятому")


def test_explicit_grouped_ordinal():
    assert rewrite.one_top_rewrite("1 250", extended_ordinal_graph("f_nom")) == "тисяча двісті п’ятдесята"
