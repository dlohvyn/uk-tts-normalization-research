"""Whole-expression math readings, ambiguity guards and source provenance."""
import pytest

from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.math_realization import expressions, realize
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision, SelectionResult
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import AnalysisResult, ClassificationPath
from nemo_text_processing.text_normalization.uk.reconstruction import reconstruct


@pytest.mark.parametrize("text,surface,reading", [
    ("Обчисліть 7+2.", "7+2", "сім плюс два"),
    ("7-3", "7-3", "сім мінус три"),
    ("Обчисліть 9−4.", "9−4", "дев’ять мінус чотири"),
    ("Вираз 2 + 6.", "2 + 6", "два плюс шість"),
    ("Добуток 4*3.", "4*3", "чотири помножити на три"),
    ("4×5", "4×5", "чотири помножити на п’ять"),
    ("Операція ділення 12÷4.", "12÷4", "дванадцять поділити на чотири"),
    ("Вираз для ділення 3/4.", "3/4", "три поділити на чотири"),
    ("Обчисліть (4+5)×2.", "(4+5)×2", "відкрити дужку чотири плюс п’ять закрити дужку помножити на два"),
    ("1+2×3", "1+2×3", "один плюс два помножити на три"),
    ("2,5−0,5", "2,5−0,5", "дві цілих п’ять десятих мінус нуль цілих п’ять десятих"),
    ("α+β", "α+β", "альфа плюс бета"),
    ("x±y", "x±y", "ікс плюс-мінус ігрек"),
    ("x=2", "x=2", "ікс дорівнює двом"),
    ("2 = 2", "2 = 2", "два дорівнює двом"),
    ("x≤9", "x≤9", "ікс менше або дорівнює дев’яти"),
    ("b>=1", "b>=1", "бе більше або дорівнює одному"),
    ("3<5", "3<5", "три менше за п’ять"),
    ("x≤3/5", "x≤3/5", "ікс менше або дорівнює трьом п’ятим"),
    ("√25", "√25", "квадратний корінь із двадцяти п’яти"),
    ("x²", "x²", "ікс у другому степені"),
    ("x⁰", "x⁰", "ікс у нульовому степені"),
    ("10^2", "10^2", "десять у другому степені"),
    ("-3+5", "-3+5", "мінус три плюс п’ять"),
])
def test_readings(text, surface, reading):
    found = list(expressions(text))
    assert len(found) == 1
    a, b, kind, spoken = found[0]
    assert (text[a:b], kind, spoken) == (surface, "MATH", reading)


@pytest.mark.parametrize("text", [
    "Дата 2024-11-12.", "Обчисліть дату 2024-11-12.",
    "Код A-123.", "Телефон +380-44-123-45-67.",
    "Сума платежу — 1/2 грн.", "На шкалі позначено +1/2.",
    "У вправі наведено мішане число 2¹⁄₂.", "Число 7 ³⁄₄.",
    "Порівняйте дроби 2/3 і 3/5.", "Значення частки — 4/8.",
    "Розмір екрана 640×480.", "Допуск: 2,5±0,1 мм.",
    "Значення 0,005 m³.", "У науковому записі множник 3×10⁴.",
    "Посилання https://example.com/?a=1&b=2.",
    "Адреса a+b@example.com.", "Код `x=2`.",
    "Залиште 7+2 дослівно.", "Не читайте x².",
    "Номер 1/2.", "3/4", "-1/2", "Параметр x=2.", "x^", "0002+3",
    "Обчисліть 1+2+3+4+5+6+7+8+9+10.",
])
def test_ambiguous_or_unsupported_is_untouched(text):
    assert not list(expressions(text))


def fixture(text):
    span = Span(0, len(text), text, None, "unclassified", "test")
    analysis = AnalysisResult(text, "strict", "uk-UA", (ClassificationPath(0, 0., True, (span,)),),
                              (), False, False, 0, 0)
    return analysis, SelectionResult(text, (Decision(span, "unclassified", "test"),))


def test_provenance_and_locks():
    analysis, result = fixture("Обчисліть 7+2.")
    updated, selected, trace = realize(analysis, result)
    assert selected.text == "Обчисліть сім плюс два."
    assert trace[0]["class"] == "MATH"
    assert reconstruct(updated, [d.choice for d in selected.decisions if d.choice]) == selected.text
    lock = ProtectedSpan(10, 11, analysis.text[10:11])
    assert realize(analysis, result, (lock,)) == (analysis, result, ())


def test_opt_in():
    assert not RuntimeConfig().math_realization
    with pytest.raises(ValueError, match="hybrid_spacy_pll"):
        RuntimeConfig(math_realization=True)
    with pytest.raises(ValueError, match="boolean"):
        RuntimeConfig(math_realization=1)
