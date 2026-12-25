"""NEMO-05I-05C1: calendar periods, academic-year validity and date ranges."""
import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.calendar_periods import roman_number_graph
from nemo_text_processing.text_normalization.uk.taggers.date_extended import read_date
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, normalize_sentence, generate_sentence_candidates,
)


@pytest.mark.parametrize(("raw", "expected"), [
    ("XXI століття", "двадцять перше століття"),
    ("XXI ст.", "двадцять перше століття"),
    ("XXI столітті", "двадцять першому столітті"),
    ("21 століття", "двадцять перше століття"),
    ("XIX століття", "дев’ятнадцяте століття"),
    ("I тисячоліття", "перше тисячоліття"),
    ("III тисячолітті", "третьому тисячолітті"),
    ("90-ті роки", "дев’яності роки"),
    ("1990-ті роки", "тисяча дев’ятсот дев’яності роки"),
    ("2010-ті роки", "дві тисячі десяті роки"),
    ("2018/2019 навчальний рік", "дві тисячі вісімнадцятий — дві тисячі дев’ятнадцятий навчальний рік"),
    ("2018/19 н. р.", "дві тисячі вісімнадцятий — дві тисячі дев’ятнадцятий навчальний рік"),
    ("1999/00 навчальний рік", "тисяча дев’ятсот дев’яносто дев’ятий — двохтисячний навчальний рік"),
    ("2020–2026 рр.", "дві тисячі двадцятий — дві тисячі двадцять шостий роки"),
    ("XX–XXI століття", "двадцяте — двадцять перше століття"),
    ("11–15 грудня", "від одинадцятого до п’ятнадцятого грудня"),
    ("11–15 грудня 2026 року", "від одинадцятого до п’ятнадцятого грудня дві тисячі двадцять шостого року"),
    ("11–15 груд. 26 р.", "від одинадцятого до п’ятнадцятого грудня двадцять шостого року"),
    ("28–29 лютого 2024 року", "від двадцять восьмого до двадцять дев’ятого лютого дві тисячі двадцять четвертого року"),
    ("29–29 лютого 2000 року", "від двадцять дев’ятого до двадцять дев’ятого лютого двохтисячного року"),
    ("28 грудня–5 січня", "від двадцять восьмого грудня до п’ятого січня"),
    ("11.12–15.12", "від одинадцятого грудня до п’ятнадцятого грудня"),
    ("11.12.2026–15.12.2026", "від одинадцятого грудня дві тисячі двадцять шостого року до п’ятнадцятого грудня дві тисячі двадцять шостого року"),
    ("28.12.2026–05.01.2027", "від двадцять восьмого грудня дві тисячі двадцять шостого року до п’ятого січня дві тисячі двадцять сьомого року"),
])
def test_calendar_period_or_range(raw, expected, check_normalization):
    check_normalization("calendar_period_range", raw, expected, lambda: normalize_sentence(raw))
    tags = classify_sentence(raw, profile="strict")
    assert "date {" in tags and tags.count("tokens {") == 1
    assert generate_sentence_candidates(raw, profile="strict")[0].text == expected
    assert read_date(raw) == expected


@pytest.mark.parametrize("raw", [
    "IIII століття", "IC століття", "0 століття", "100 століття",
    "X тисячоліття", "95-ті роки", "00-ті роки",
    "2018/2020 навчальний рік", "2018/20 н. р.", "9999/00 навчальний рік",
    "28–29 лютого 2025 року", "30–31 квітня", "29–30 лютого",
    "31 квітня–5 травня", "29.02.1900–01.03.1900",
    "11 – 15 грудня", "11.12–15.13",
])
def test_unresolved_calendar(raw, check_normalization):
    check_normalization("protected_calendar", raw, raw, lambda: normalize_sentence(raw))
    assert "date {" not in classify_sentence(raw, profile="strict")
    with pytest.raises(rewrite.Error):
        read_date(raw)


@pytest.mark.parametrize(("raw", "expected"), [
    ("I", "1"), ("IV", "4"), ("IX", "9"), ("XL", "40"),
    ("XCIX", "99"), ("MCMXCIX", "1999"), ("MMMCMXCIX", "3999"),
])
def test_roman_canonical(raw, expected):
    assert rewrite.one_top_rewrite(raw, roman_number_graph(3999)) == expected


@pytest.mark.parametrize("raw", ["", "IIII", "IIV", "IC", "VX", "MMMM", "xxi"])
def test_roman_invalid(raw):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(raw, roman_number_graph(3999))


def test_period_class_boundaries():
    assert "fraction {" in classify_sentence("2018/2019", profile="strict")
    assert "fraction {" in classify_sentence("2018/19", profile="strict")
    assert "duration {" in classify_sentence("2 роки", profile="strict")
    assert "cardinal {" in classify_sentence("2026", profile="strict")
    tags = classify_sentence("від 12 січня до 28 січня", profile="strict")
    assert tags.count("date {") == 2
    assert normalize_sentence("XXI століття", profile="legacy") == "XXI століття"


def test_period_profile_isolation():
    raw = "2018/19 навчальний рік"
    strict = generate_sentence_candidates(raw, profile="strict")
    assert generate_sentence_candidates(raw, profile="expand") == strict
    assert generate_sentence_candidates(raw, profile="simplify") == strict
