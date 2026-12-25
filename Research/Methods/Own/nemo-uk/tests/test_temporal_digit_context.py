from dataclasses import replace
from types import SimpleNamespace

import pytest

from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.protection import ProtectedSpan
from uk_tn_runtime.temporal_digit_context import (
    TemporalDigitSelector, digit_label, local_context, proposals, temporal_label,
)
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.contextual_selection import select_analysis
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import (
    Alternative, AnalysisResult, ClassificationPath,
)
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def fixture(text, raw, kinds):
    start = text.index(raw)
    span = Span(start, start + len(raw), raw, kinds[0][0], "classified", "value")
    alts = tuple(Alternative(i, replace(span, semiotic_class=kind), mode,
                 (Candidate(reading, 0.0),), (0,) if i == 0 else (), "probe", False)
                 for i, (kind, mode, reading) in enumerate(kinds))
    return AnalysisResult(text, "strict", "uk-UA", (ClassificationPath(0, 0., True, (span,)),),
                          alts, False, False, 0, 0)


@pytest.mark.parametrize("raw,left,right,expected", [
    ("02:30", "На годиннику ", "", "TIME"),
    ("02:30", "Початок о ", "", "TIME"),
    ("02:30", "Тривалість у годинах і хвилинах — ", "", "DURATION/HM"),
    ("02:30", "Тривалість подорожі в хвилинах і секундах — ", "", "DURATION/MS"),
    ("02:30", "Тривалість ", " у форматі хвилини:секунди", "DURATION/MS"),
    ("01:02:03", "Тривалість у годинах, хвилинах і секундах — ", "", "DURATION/HMS"),
    ("01:02:03", "Зараз ", "", "TIME"),
    ("02:30", "Тривалість — ", "", None),
    ("02:30", "Не час на годиннику — ", "", None),
    ("02:30", "Годинник показує тривалість — ", "", None),
    ("25:30", "На годиннику ", "", None),
    ("12:70", "Зараз ", "", None),
    ("02:30", "Значення — ", "", None),
])
def test_temporal_evidence(raw, left, right, expected):
    assert temporal_label(raw, left, right) == expected


@pytest.mark.parametrize("text,raw,expected", [
    ("Повторіть цифру 0.", "0", "DIGIT"),
    ("Прочитайте по цифрах послідовність 007.", "007", "DIGIT"),
    ("Прочитайте 1 2 3 по цифрах.", "1 2 3", "DIGIT"),
    ("Число 123 і послідовність цифр 123 читаються по-різному.", "123", "CARDINAL"),
    ("Не читайте по цифрах 123.", "123", None),
    ("Кількість 123 предмети.", "123", None),
])
def test_digit_evidence(text, raw, expected):
    start = text.index(raw)
    assert digit_label(raw, *local_context(text, start, start + len(raw))) == expected


def test_neighboring_expressions_do_not_share_evidence():
    text = "На годиннику 09:30, тривалість у хвилинах і секундах — 09:30."
    a = text.index("09:30")
    b = text.rindex("09:30")
    assert temporal_label("09:30", *local_context(text, a, a + 5)) == "TIME"
    assert temporal_label("09:30", *local_context(text, b, b + 5)) == "DURATION/MS"


def test_exact_span_selection_and_protection():
    text = "Тривалість у хвилинах і секундах — 02:30."
    a = fixture(text, "02:30", [("TIME", None, "друга година тридцять хвилин"),
         ("DURATION", "HM", "дві години тридцять хвилин"),
         ("DURATION", "MS", "дві хвилини тридцять секунд")])
    updated, choices, trace = proposals(a)
    sink = SimpleNamespace(trace=[])
    class Delegate:
        def choose(self, context):
            raise AssertionError("Unexpected fallback")
    result = select_analysis(updated, TemporalDigitSelector(Delegate(), sink, choices, trace))
    assert result.text == "Тривалість у хвилинах і секундах — дві хвилини тридцять секунд."
    assert sink.trace[0]["semantic_label"] == "DURATION/MS"
    span = a.paths[0].spans[0]
    lock = ProtectedSpan(span.start, span.end, span.surface)
    assert proposals(a, (lock,)) == (a, {}, ())
    limited = replace(a, alternatives=(replace(a.alternatives[0], candidate_limit_reached=True),
                                       replace(a.alternatives[1], candidate_limit_reached=True),
                                       replace(a.alternatives[2], candidate_limit_reached=True)))
    assert proposals(limited) == (limited, {}, ())


def test_grouping_uses_existing_digit_grammar():
    a = fixture("Озвучте послідовність 12 345 за поданими групами.", "12 345",
                [("DIGIT", "DIGIT_BY_DIGIT", "один два три чотири п’ять")])
    updated, choices, trace = proposals(a)
    assert trace[0]["generated"]
    assert choices[(a.paths[0].spans[0].start, a.paths[0].spans[0].end)] == Choice(1)
    assert updated.alternatives[-1].candidates[0].text == "дванадцять триста сорок п’ять"


def test_config_is_opt_in():
    assert not RuntimeConfig().temporal_digit_context
    with pytest.raises(ValueError, match="hybrid_spacy_pll"):
        RuntimeConfig(temporal_digit_context=True)


def test_unclassified_sequence_keeps_terminal_punctuation():
    text = "Прочитайте по цифрах 1 2 3."
    a = fixture(text, "1 2 3.", [(None, None, "")])
    a = replace(a, alternatives=())
    updated, choices, trace = proposals(a)
    assert trace[0]["generated"]
    assert updated.alternatives[-1].candidates[0].text == "один два три."
    assert choices[(a.paths[0].spans[0].start, a.paths[0].spans[0].end)] == Choice(0)


def test_plain_sequence_does_not_imply_digit_reading():
    text = "Послідовність 123 описує вимірювання."
    start = text.index("123")
    assert digit_label("123", *local_context(text, start, start + 3)) is None


def test_fixed_group_direction():
    a = fixture("Озвучте ряд цифр 12345 групами по дві цифри від правого краю.",
                "12345", [("DIGIT", "DIGIT_BY_DIGIT", "один два три чотири п’ять")])
    updated, _, trace = proposals(a)
    assert trace[0]["generated"]
    assert updated.alternatives[-1].candidates[0].text == "один двадцять три сорок п’ять"


@pytest.mark.parametrize("text,raw,expected", [
    ("Прочитайте послідовність цифр 12 34 56 групами по дві цифри.",
     "12 34 56", "дванадцять тридцять чотири п’ятдесят шість"),
    ("Прочитайте ряд цифр 723105 групами з однієї, двох і трьох цифр відповідно.",
     "723105", "сім двадцять три сто п’ять"),
    ("Озвучте послідовність цифр 0765432, розбивши її справа на групи по три цифри.",
     "0765432", "нуль сімсот шістдесят п’ять чотириста тридцять два"),
])
def test_explicit_group_variations(text, raw, expected):
    a = fixture(text, raw, [("DIGIT", "DIGIT_BY_DIGIT", "digits")])
    updated, _, trace = proposals(a)
    assert trace[0]["generated"]
    assert updated.alternatives[-1].candidates[0].text == expected
