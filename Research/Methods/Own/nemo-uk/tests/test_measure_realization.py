"""Source-local measurement realization and provenance."""
from dataclasses import replace

import pytest

from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.measure_realization import expressions, realize
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision, SelectionResult
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import AnalysisResult, ClassificationPath
from nemo_text_processing.text_normalization.uk.reconstruction import reconstruct


@pytest.mark.parametrize("text,surface,reading", [
    ("Габарити: 10×20×30 см.", "10×20×30 см", "десять на двадцять на тридцять сантиметрів"),
    ("Роздільна здатність екрана: 1280×720.", "1280×720", "тисяча двісті вісімдесят на сімсот двадцять"),
    ("Співвідношення сторін: 4:3.", "4:3", "чотири до трьох"),
    ("1:1", None, None),
    ("Допуск: 8±0,2 мм.", "8±0,2 мм", "вісім плюс-мінус нуль цілих дві десятих міліметра"),
    ("≤7 кг", "≤7 кг", "не більше ніж сім кілограмів"),
    ("−6–+2 °C", "−6–+2 °C", "від мінус шести до плюс двох градусів Цельсія"),
    ("40 см–1 м", "40 см–1 м", "від сорока сантиметрів до одного метра"),
    ("від 5 кг до 7 кг", "від 5 кг до 7 кг", "від п’яти кілограмів до семи кілограмів"),
    ("6 л/100 км", "6 л/100 км", "шість літрів на сто кілометрів"),
    ("1 м 25 см", "1 м 25 см", "один метр двадцять п’ять сантиметрів"),
    ("5 тис. м", "5 тис. м", "п’ять тисяч метрів"),
    ("2,5 млн км", "2,5 млн км", "дві цілих п’ять десятих мільйона кілометрів"),
    ("2–3 млн км", "2–3 млн км", "від двох до трьох мільйонів кілометрів"),
    ("від 1 до 2 тис. м", "від 1 до 2 тис. м", "від однієї до двох тисяч метрів"),
    ("Позначку поставили на 2 м.", "2 м", "двох метрах"),
    ("Позначку поставили на 2,5 м.", "2,5 м", "двох цілих п’яти десятих метра"),
    ("Вантаж обмежили 3 т.", "3 т", "трьома тоннами"),
    ("Датчик на висоті 6 м.", "6 м", "шести метрів"),
    ("один KiB", "один KiB", "один кібібайт"),
    ("16 GiB", "16 GiB", "шістнадцять гібібайтів"),
    ("21 ‰", "21 ‰", "двадцять одне проміле"),
    ("80 км/год", "80 км/год", "вісімдесят кілометрів за годину"),
])
def test_measure_readings(text, surface, reading):
    found = list(expressions(text))
    if surface is None:
        assert not found
        return
    assert len(found) == 1
    start, end, kind, spoken = found[0]
    assert text[start:end] == surface
    assert kind == "MEASURE"
    assert spoken == reading


@pytest.mark.parametrize("text", [
    "2×3", "7+2", "код 4:3", "залиште 5 кг дослівно",
    "1 м/невідомо", "001 кг", "2×3×4",
    "Співвідношення сторін. Зараз 12:30.",
    "Розмір коробки. Приклад 2×3.",
])
def test_ambiguous_or_unsupported_is_left_alone(text):
    assert not list(expressions(text))


def fixture(text):
    span = Span(0, len(text), text, None, "unclassified", "test")
    analysis = AnalysisResult(text, "strict", "uk-UA", (ClassificationPath(0, 0., True, (span,)),),
                              (), False, False, 0, 0)
    return analysis, SelectionResult(text, (Decision(span, "unclassified", "test"),))


def test_provenance_and_locks():
    analysis, result = fixture("Розмір: 2×3 см.")
    updated, selected, trace = realize(analysis, result)
    assert selected.text == "Розмір: два на три сантиметри."
    assert trace[0]["class"] == "MEASURE"
    assert reconstruct(updated, [d.choice for d in selected.decisions if d.choice]) == selected.text
    lock = ProtectedSpan(8, 9, analysis.text[8:9])
    assert realize(analysis, result, (lock,)) == (analysis, result, ())


def test_opt_in():
    assert not RuntimeConfig().measure_realization
    with pytest.raises(ValueError, match="hybrid_spacy_pll"):
        RuntimeConfig(measure_realization=True)
    with pytest.raises(ValueError, match="boolean"):
        RuntimeConfig(measure_realization=1)
