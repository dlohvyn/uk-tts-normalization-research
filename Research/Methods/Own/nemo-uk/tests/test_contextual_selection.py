"""Rule selector unit and integration tests. Synthetic cases are not TEST gold."""
from dataclasses import replace
import pytest
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import (
    AnalysisResult, ClassificationPath, Alternative,
)
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    Decision, select_analysis, normalize_contextual,
)
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def synthetic(label, surface, specs, primary="CARDINAL"):
    text = label + surface
    s = Span(len(label), len(text), surface, primary, "classified", "value")
    alternatives = tuple(Alternative(i, replace(s, semiotic_class=kind), mode,
                         tuple(Candidate(t, c) for t, c in readings),
                         (0,) if kind == primary and mode is None else (),
                         "test", False)
                         for i, (kind, mode, readings) in enumerate(specs))
    return AnalysisResult(text, "strict", None, (ClassificationPath(0, 0, True, (s,)),),
                          alternatives, False, False, 0, 0)


NUMBERS = (("CARDINAL", None, (("двадцять п’ять", 0),)),
           ("DIGIT", "DIGIT_BY_DIGIT", (("два п’ять", 0),)))
CLOCK = (("TIME", None, (("друга година тридцять хвилин", 0),)),
         ("DURATION", "HM", (("дві години тридцять хвилин", 0),)),
         ("DURATION", "MS", (("дві хвилини тридцять секунд", 0),)))


@pytest.mark.parametrize(("label", "expected", "reason"), [
    ("Код: ", "Код: два п’ять", "explicit_context_rule"),
    ("Кількість: ", "Кількість: двадцять п’ять", "explicit_context_rule"),
    ("Значення: ", "Значення: 25", "ambiguous_interpretation"),
    ("Пін-код: ", "Пін-код: два п’ять", "explicit_context_rule"),
    ("Штрихкод: ", "Штрихкод: 25", "ambiguous_interpretation"),
    ("Код: інше. ", "Код: інше. 25", "ambiguous_interpretation"),
])
def test_integer_context(label, expected, reason):
    result = select_analysis(synthetic(label, "25", NUMBERS))
    assert result.text == expected
    assert result.decisions[0].reason == reason


@pytest.mark.parametrize(("label", "expected", "reason"), [
    ("Час: ", "Час: друга година тридцять хвилин", "explicit_context_rule"),
    ("Тривалість (год:хв): ", "Тривалість (год:хв): дві години тридцять хвилин", "explicit_context_rule"),
    ("Тривалість (хв:с): ", "Тривалість (хв:с): дві хвилини тридцять секунд", "explicit_context_rule"),
    ("Тривалість: ", "Тривалість: 2:30", "context_does_not_resolve_interpretation"),
    ("", "2:30", "ambiguous_interpretation"),
    ("Тривалість (год:хв:с): ", "Тривалість (год:хв:с): 2:30", "requested_interpretation_unavailable"),
])
def test_clock_context(label, expected, reason):
    result = select_analysis(synthetic(label, "2:30", CLOCK, "TIME"))
    assert result.text == expected
    assert result.decisions[0].reason == reason


def test_missing_requested_class():
    result = select_analysis(synthetic("Кількість: ", "007",
        (("DIGIT", "DIGIT_BY_DIGIT", (("нуль нуль сім", 0),)),), "DIGIT"))
    assert result.text == "Кількість: 007"
    assert result.decisions[0].reason == "requested_interpretation_unavailable"


def test_unique_grammar_default():
    result = select_analysis(synthetic("", "5 кг",
        (("MEASURE", None, (("п’ять кілограмів", 0),)),), "MEASURE"))
    assert result.text == "п’ять кілограмів"
    assert result.decisions[0].reason == "wf_st_default"


def test_lexical_abstention():
    result = select_analysis(synthetic("", "т/к", (("ABBREVIATION", None,
        (("телеканал", 0), ("телекомпанія", 1))),), "ABBREVIATION"))
    assert result.text == "т/к"
    assert result.decisions[0].reason == "unresolved_lexical_reading"


def test_equal_cost_abstention():
    result = select_analysis(synthetic("", "25", (("CARDINAL", None,
        (("двадцять п’ять", 0), ("двадцяти п’яти", 0))),)))
    assert result.text == "25"
    assert result.decisions[0].reason == "ambiguous_or_empty_verbalization"


def test_unclassified_no_implicit_edit():
    result = select_analysis(synthetic("", "25", NUMBERS[:1], None))
    assert result.text == "25"
    assert result.decisions[0].reason == "unclassified_without_context"


def test_selector_choice_validation():
    analysis = synthetic("", "25", NUMBERS)
    class InvalidSelector:
        def choose(self, ctx):
            return Decision(ctx.span, "selected", "test", Choice(999))
    with pytest.raises(ValueError, match="outside available"):
        select_analysis(analysis, InvalidSelector())


def test_different_boundary_not_selected():
    analysis = synthetic("", "25", NUMBERS[:1])
    alt = replace(analysis.alternatives[0], alternative_id=1,
                  span=replace(analysis.alternatives[0].span, start=1, surface="5"))
    result = select_analysis(replace(analysis, alternatives=analysis.alternatives + (alt,)))
    assert result.text == "двадцять п’ять"


@pytest.mark.parametrize(("raw", "locale", "expected"), [
    ("Код: 25.", None, "Код: два п’ять."),
    ("Кількість: 25.", None, "Кількість: двадцять п’ять."),
    ("Час: 2:30.", None, "Час: друга година тридцять хвилин."),
    ("Тривалість: 2:30.", None, "Тривалість: 2:30."),
    ("Тривалість (хв:с): 2:30.", None, "Тривалість (хв:с): дві хвилини тридцять секунд."),
    ("Дата: 3/4.", "en-US", "Дата: четверте березня."),
    ("Дріб: 3/4.", "en-US", "Дріб: три четвертих."),
    ("Маса: 5 кг.", None, "Маса: п’ять кілограмів."),
    ("150 грн 125 коп.", None, "150 грн 125 коп."),
    ("  Код: (25).  ", None, "  Код: (два п’ять).  "),
])
def test_contextual_integration(raw, locale, expected, check_normalization):
    check_normalization("contextual_selection", raw, expected,
        lambda: normalize_contextual(raw, format_locale=locale)[1].text)
