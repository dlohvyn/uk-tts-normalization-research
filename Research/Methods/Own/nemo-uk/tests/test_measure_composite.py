"""NEMO-05I-04C: registered units, pairs, ranges and class contrasts."""
import pytest
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, normalize_sentence, generate_sentence_candidates,
)

@pytest.mark.parametrize(("raw", "expected"), [
    ("150 кілограмів", "сто п’ятдесят кілограмів"),
    ("2 дм", "два дециметри"),
    ("5 км²", "п’ять квадратних кілометрів"),
    ("2 га", "два гектари"),
    ("10 см³", "десять кубічних сантиметрів"),
    ("−10 °F", "мінус десять градусів Фаренгейта"),
    ("300 K", "триста кельвінів"),
    ("90°", "дев’яносто градусів"),
    ("5 м/с", "п’ять метрів за секунду"),
    ("90 км/год", "дев’яносто кілометрів за годину"),
    ("5 W", "п’ять ватів"),
    ("2 кВт", "два кіловати"),
    ("1 МВт", "один мегават"),
    ("2 Дж", "два джоулі"),
    ("1 кВт·год", "одна кіловат-година"),
    ("2 кВт⋅год", "дві кіловат-години"),
    ("150 kWh", "сто п’ятдесят кіловат-годин"),
    ("12 V", "дванадцять вольтів"),
    ("2 кВ", "два кіловольти"),
    ("3 А", "три ампери"),
    ("5 мА", "п’ять міліамперів"),
    ("50 Hz", "п’ятдесят герців"),
    ("2 кГц", "два кілогерци"),
    ("5 MHz", "п’ять мегагерців"),
    ("3 GHz", "три гігагерци"),
    ("5 Па", "п’ять паскалів"),
    ("2 kPa", "два кілопаскалі"),
    ("5 hPa", "п’ять гектопаскалів"),
    ("5‰", "п’ять проміле"),
    ("8 bit", "вісім бітів"),
    ("2 B", "два байти"),
    ("5 kB", "п’ять кілобайтів"),
    ("2 MB", "два мегабайти"),
    ("16 GB", "шістнадцять гігабайтів"),
    ("2 TB", "два терабайти"),
    ("10 in", "десять дюймів"),
    ("5 ft", "п’ять футів"),
    ("2 yd", "два ярди"),
    ("2 mi", "дві милі"),
    ("5 oz", "п’ять унцій"),
    ("5 lb", "п’ять фунтів"),
    ("60 mph", "шістдесят миль за годину"),
    ("5 gal", "п’ять галонів"),
    ("1 м 25 см", "один метр двадцять п’ять сантиметрів"),
    ("2 км 500 м", "два кілометри п’ятсот метрів"),
    ("2 кг 500 г", "два кілограми п’ятсот грамів"),
    ("1 л 250 мл", "один літр двісті п’ятдесят мілілітрів"),
    ("5 ft 10 in", "п’ять футів десять дюймів"),
    ("1 м 0 см", "один метр нуль сантиметрів"),
    ("−1 м 25 см", "мінус один метр двадцять п’ять сантиметрів"),
    ("5 кг–7 кг", "п’ять кілограмів — сім кілограмів"),
    ("60–90 км/год", "шістдесят кілометрів за годину — дев’яносто кілометрів за годину"),
    ("2,5–3 кг", "дві цілих і п’ять десятих кілограма — три кілограми"),
    ("1/2–3/4 кг", "одна друга кілограма — три четвертих кілограма"),
    ("½–¾ л", "одна друга літра — три четвертих літра"),
    ("5–10 м²", "п’ять квадратних метрів — десять квадратних метрів"),
])
def test_measure_composite(raw, expected, check_normalization):
    check_normalization("measure_composite", raw, expected, lambda: normalize_sentence(raw))
    tagged = classify_sentence(raw, profile="strict")
    assert "measure {" in tagged and tagged.count("tokens {") == 1

@pytest.mark.parametrize("raw", ["1 м 125 см", "25 см 1 м", "1,5 м 25 см",
                                "1 м −25 см", "5 ft 12 in", "1/0 км/год",
                                "1,1234567 kWh", "5 кг–7 л"])
def test_measure_deferred(raw, check_normalization):
    check_normalization("protected_measure", raw, raw, lambda: normalize_sentence(raw))

def test_independent_measurements():
    for raw in ("2 кг і 500 г", "2 кг 5 л"):
        assert classify_sentence(raw, profile="strict").count("measure {") == 2
    assert "duration {" in classify_sentence("2 год 30 хв", profile="strict")
    assert "money {" in classify_sentence("150 грн", profile="strict")
    assert "time {" in classify_sentence("14:30", profile="strict")

def test_measure_profile_isolation():
    assert normalize_sentence("90 км/год", profile="legacy") != normalize_sentence("90 км/год")
    assert generate_sentence_candidates("2,5 кг", profile="strict") == generate_sentence_candidates(
        "2,5 кг", profile="expand")
