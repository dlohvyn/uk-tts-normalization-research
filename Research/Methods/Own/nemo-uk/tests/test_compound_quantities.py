"""Whole-span quantity readings, boundaries and source protection."""
from dataclasses import replace

import pytest

from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.compound_quantities import expressions, realize
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision, SelectionResult
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import (
    Alternative, AnalysisResult, ClassificationPath,
)
from nemo_text_processing.text_normalization.uk.reconstruction import Choice, reconstruct


@pytest.mark.parametrize("text,surface,reading", [
    ("−255.60 GBP", "−255.60 GBP", "мінус двісті п’ятдесят п’ять фунтів стерлінгів шістдесят пенні"),
    ("протягом 2 год.", "2 год", "двох годин"),
    ("на 1 годину", "1 годину", "одну годину"),
    ("Після 21 хв", "21 хв", "двадцяти однієї хвилини"),
    ("від 1 до 2 год", "від 1 до 2 год", "від однієї до двох годин"),
    ("1 год 15 хв–2 год 30 хв", "1 год 15 хв–2 год 30 хв",
     "від однієї години п’ятнадцяти хвилин до двох годин тридцяти хвилин"),
    ("100–150,50 грн", "100–150,50 грн", "від ста гривень до ста п’ятдесяти гривень п’ятдесяти копійок"),
    ("£100–150", "£100–150", "від ста до ста п’ятдесяти фунтів стерлінгів"),
    ("20 грн 50 коп.", "20 грн 50 коп", "двадцять гривень п’ятдесят копійок"),
    ("1,125 KWD", "1,125 KWD", "один кувейтський динар сто двадцять п’ять філсів"),
    ("2,5 GBP", "2,5 GBP", "дві цілих п’ять десятих фунта стерлінгів"),
    ("1,50 KWD", "1,50 KWD", "одна ціла п’ятдесят сотих кувейтського динара"),
    ("1,50 UAH", "1,50 UAH", "одна гривня п’ятдесят копійок"),
    ("2 грн/кг", "2 грн/кг", "дві гривні за кілограм"),
    ("2 1/2 грн", "2 1/2 грн", "дві цілих одна друга гривні"),
    ("½–¾ грн", "½–¾ грн", "від однієї другої до трьох четвертих гривні"),
    ("Дорівнює 2 грн", "2 грн", "двом гривням"),
    ("Обмежилися 2 годинами", "2 годинами", "двома годинами"),
    ("Протягом 2 міс.", "2 міс", "двох місяців"),
    ("Строк дії угоди — 1,5 р.", "1,5 р", "одна ціла п’ять десятих року"),
    ("2 міс. 3 дн.", "2 міс. 3 дн", "два місяці три дні"),
    ("Тривалість — 4 р. 3 міс.", "4 р. 3 міс", "чотири роки три місяці"),
    ("Тривалість у британському записі — 1 yr 2 mths.", "1 yr 2 mths", "один рік два місяці"),
    ("2 milliseconds", "2 milliseconds", "дві мілісекунди"),
    ("Тривалість у таблиці — 5400 р.", "5400 р", "п’ять тисяч чотириста років"),
    ("На ремонт виділили ½ млн грн.", "½ млн грн", "одну другу мільйона гривень"),
    ("1000000000000 GBP", "1000000000000 GBP", "трильйон фунтів стерлінгів"),
    ("до 2000000000000 грн", "2000000000000 грн", "двох трильйонів гривень"),
])
def test_whole_span_reading(text, surface, reading):
    found = list(expressions(text))
    assert len(found) == 1
    start, end, _, spoken = found[0]
    assert text[start:end] == surface
    assert spoken == reading


@pytest.mark.parametrize("text", [
    "На годиннику 09:30", "залиште 2 год дослівно", "у 2025 році",
    "У 2024 року", "2 годинний", "код X2USD", "1/0 грн", "001 грн",
    "1 р.", "2024 р.",
])
def test_no_unsupported_composition(text):
    assert list(expressions(text)) == []


def test_no_composition_across_lines():
    assert len(list(expressions("2 год\n15 хв"))) == 2


def test_locale_controls_comma_grouping():
    assert list(expressions("1,000 USD", "en-US"))[0][3] == "тисяча доларів США"
    assert "ціла" in list(expressions("1,000 USD", "uk-UA"))[0][3]


def fixture(text):
    span = Span(0, len(text), text, None, "unclassified", "test")
    analysis = AnalysisResult(text, "strict", "uk-UA", (ClassificationPath(0, 0., True, (span,)),),
                              (), False, False, 0, 0)
    result = SelectionResult(text, (Decision(span, "unclassified", "test"),))
    return analysis, result


def test_reconstruction_and_protection():
    analysis, result = fixture("Ціна: 20 грн 50 коп.")
    updated, selected, trace = realize(analysis, result)
    assert selected.text == "Ціна: двадцять гривень п’ятдесят копійок."
    assert len(trace) == 1
    assert reconstruct(updated, [d.choice for d in selected.decisions if d.choice]) == selected.text
    lock = ProtectedSpan(12, 18, analysis.text[12:18])
    assert realize(analysis, result, (lock,)) == (analysis, result, ())


def test_cannot_split_a_previously_selected_edit():
    analysis, result = fixture("Ціна: 20 грн.")
    span = analysis.paths[0].spans[0]
    alt = Alternative(0, span, None, (Candidate("змінено", 0.),), (), "test", False)
    analysis = replace(analysis, alternatives=(alt,))
    result = SelectionResult("змінено", (Decision(span, "selected", "test", Choice(0)),))
    assert realize(analysis, result) == (analysis, result, ())


def test_opt_in_config():
    assert not RuntimeConfig().compound_quantities
    with pytest.raises(ValueError, match="hybrid_spacy_pll"):
        RuntimeConfig(compound_quantities=True)
    with pytest.raises(ValueError, match="boolean"):
        RuntimeConfig(compound_quantities=1)
