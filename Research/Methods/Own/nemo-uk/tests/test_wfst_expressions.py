"""Native WFST expression relations and sentence-level regression boundaries."""
import pynini
from pynini.lib import rewrite
import pytest

from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, normalize_sentence,
)
from nemo_text_processing.text_normalization.uk.taggers.math import math_graph, strong_math_graph
from nemo_text_processing.text_normalization.uk.taggers.measure_expression import measure_graph


@pytest.mark.parametrize("written,spoken", [
    ("7+2", "сім плюс два"),
    ("8/4", "вісім поділити на чотири"),
    ("x>=7", "ікс більше або дорівнює семи"),
    ("x≤3/5", "ікс менше або дорівнює трьом п’ятим"),
    ("x²", "ікс у другому степені"),
    ("√25", "квадратний корінь із двадцяти п’яти"),
    ("(4+5)×2", "відкрити дужку чотири плюс п’ять закрити дужку помножити на два"),
    ("2,5×3", "дві цілих п’ять десятих помножити на три"),
    ("α+β", "альфа плюс бета"),
])
def test_math_relation(written, spoken):
    assert rewrite.one_top_rewrite(written, math_graph()) == spoken


@pytest.mark.parametrize("written", ["3/4", "+1/2", "7-3", "4×3", "3×10⁴", "+380-44", "2024-11-12"])
def test_ambiguous_math_requires_context(written):
    with pytest.raises(rewrite.Error):
        rewrite.one_top_rewrite(written, strong_math_graph())


@pytest.mark.parametrize("written,spoken", [
    ("5 кг", "п’ять кілограмів"),
    ("1,50 м", "одна ціла п’ятдесят сотих метра"),
    ("10×20×30 см", "десять на двадцять на тридцять сантиметрів"),
    ("5–7 кг", "від п’яти до семи кілограмів"),
    ("−6–+2 °C", "від мінус шести до плюс двох градусів Цельсія"),
    ("40 см–1 м", "від сорока сантиметрів до одного метра"),
    ("6 л/100 км", "шість літрів на сто кілометрів"),
    ("8±0,2 мм", "вісім плюс-мінус нуль цілих дві десятих міліметра"),
    ("≤7 кг", "не більше ніж сім кілограмів"),
    ("5 тис. м", "п’ять тисяч метрів"),
    ("2,5 млн км", "дві цілих п’ять десятих мільйона кілометрів"),
    ("2–3 млн км", "від двох до трьох мільйонів кілометрів"),
    ("1 м 25 см", "один метр двадцять п’ять сантиметрів"),
    ("16 GiB", "шістнадцять гібібайтів"),
])
def test_measure_relation(written, spoken):
    assert rewrite.one_top_rewrite(written, measure_graph()) == spoken


@pytest.mark.parametrize("source,expected,tag", [
    ("Запишіть операцію 8/4.", "Запишіть операцію вісім поділити на чотири.", "math"),
    ("Запишіть операцію 3/4.", "Запишіть операцію три поділити на чотири.", "math"),
    ("У формулі маємо x=2.", "У формулі маємо ікс дорівнює двом.", "math"),
    ("x=2", "ікс дорівнює двом", "math"),
    ("Довжина зросла до 2,5 м.", "Довжина зросла до двох цілих п’яти десятих метра.", "measuregen"),
    ("Роздільна здатність екрана: 1280×720.",
     "Роздільна здатність екрана: тисяча двісті вісімдесят на сімсот двадцять.", "measuredim"),
    ("Співвідношення сторін: 4:3.", "Співвідношення сторін: чотири до трьох.", "measureratio"),
])
def test_native_sentence_context(source, expected, tag):
    options = dict(profile="strict", wfst_extensions=True)
    assert f"{tag} {{" in classify_sentence(source, **options)
    assert normalize_sentence(source, **options) == expected


@pytest.mark.parametrize("source", [
    "Кінцева зупинка — с. Опішня.",
    "Ми живемо у Київській обл. неподалік лісу.",
    "Код A-123.", "Дата 2024-11-12.", "Параметр 3/4.",
    "Параметр x=2.", "Посилання https://example.com/?x=2.",
    "Формула: 2024-11-12.", "Формула: 12/11/2024.", "Формула: A-123.",
    "Формула: +380-44.", "Формула: 3×10⁴.", "Формула: 3/4.",
    "Напишіть дослівно 7+2.", "Залиште без змін 5–7 кг.",
    "Код 7+2.", "Пароль: 7+2.", "7+2 прочитайте дослівно.",
])
def test_native_baseline_boundaries(source):
    assert normalize_sentence(source, profile="strict", wfst_extensions=True) == normalize_sentence(
        source, profile="strict")


def test_opt_in_default():
    assert normalize_sentence("7+2", profile="strict") != normalize_sentence(
        "7+2", profile="strict", wfst_extensions=True)


@pytest.mark.parametrize("source", [
    "Вибрано модель тестового блока LM 7 A.",
    "Модель умовного маршрутизатора: NP 15 B.",
])
def test_legacy_model_identifiers(source):
    assert normalize_sentence(source, profile="legacy", wfst_extensions=True) == normalize_sentence(
        source, profile="legacy")


def test_english_locale_comma_guard():
    from nemo_text_processing.text_normalization.uk.wfst_extensions import protected_sentence_domain
    source = pynini.accep(pynini.escape("Довжина — 1,234 m."))
    assert pynini.compose(source, protected_sentence_domain(True)).num_states()
    assert not pynini.compose(source, protected_sentence_domain(False)).num_states()


def test_explicit_english_measurement_keeps_locale_policy():
    source = "Довжина — 1,234 m."
    options = dict(profile="strict", format_locale="en-US")
    assert normalize_sentence(source, wfst_extensions=True, **options) == normalize_sentence(source, **options)
