"""ARCH-02: bounded classification paths, explicit ambiguity and reconstruction."""
import pytest
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import (
    analyze_sentence, _shortlist, AnalysisResult, Alternative,
)
from nemo_text_processing.text_normalization.uk.reconstruction import Choice, reconstruct
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.sentence_candidates import classify_sentence


def _matching(result, surface, kind, interpretation=None):
    return [a for a in result.alternatives if a.span.surface == surface and
            a.span.semiotic_class == kind and a.interpretation == interpretation]


def test_time_duration_automatic():
    result = analyze_sentence("Час 2:30.")
    assert _matching(result, "2:30", "TIME")[0].candidates[0].text == "друга година тридцять хвилин"
    assert _matching(result, "2:30", "DURATION", "HM")[0].candidates[0].text == "дві години тридцять хвилин"
    assert _matching(result, "2:30", "DURATION", "MS")[0].candidates[0].text == "дві хвилини тридцять секунд"
    assert reconstruct(result, [Choice(_matching(result, "2:30", "DURATION", "HM")[0].alternative_id)]) == (
        "Час дві години тридцять хвилин.")
    assert all(not a.path_ids for a in _matching(result, "2:30", "DURATION", "MS"))


def test_cardinal_digit_automatic():
    result = analyze_sentence("Код 25.")
    assert _matching(result, "25", "CARDINAL")
    digit = _matching(result, "25", "DIGIT", "DIGIT_BY_DIGIT")[0]
    assert digit.candidates[0].text == "два п’ять"
    assert result.text[digit.span.start:digit.span.end] == "25"
    assert reconstruct(result, [Choice(digit.alternative_id)]) == "Код два п’ять."


def test_duration_beyond_clock():
    result = analyze_sentence("25:30")
    assert not _matching(result, "25:30", "TIME")
    assert _matching(result, "25:30", "DURATION", "HM")
    assert _matching(result, "25:30", "DURATION", "MS")


def test_explicit_date_locale():
    result = analyze_sentence("3/4", format_locale="en-US")
    assert _matching(result, "3/4", "FRACTION")
    assert _matching(result, "3/4", "DATE", "en-US")[0].candidates[0].text == "четверте березня"
    assert not _matching(analyze_sentence("3/4"), "3/4", "DATE", "en-US")


def test_protected_compound_not_partially_normalized():
    raw = "150 грн 125 коп."
    result = analyze_sentence(raw)
    assert not result.alternatives
    assert reconstruct(result, []) == raw


def test_primary_path_and_bounds():
    raw = "25 і 5-й"
    result = analyze_sentence(raw, max_paths=4, max_candidates=4)
    primary = result.paths[0]
    assert primary.primary
    assert len(result.paths) <= 4
    assert sum(p.primary for p in result.paths) == 1
    assert all(p.cost >= primary.cost for p in result.paths)
    assert all(raw[s.start:s.end] == s.surface for p in result.paths for s in p.spans)
    assert all(len(a.candidates) <= 4 for a in result.alternatives)
    assert "cardinal {" in classify_sentence(raw, profile="strict")


def test_path_limit():
    result = analyze_sentence("25", max_paths=1)
    assert len(result.paths) == 1 and result.paths[0].primary


def test_probe_budget():
    result = analyze_sentence("25 і 30", max_probes=1, max_paths=1)
    assert result.probes_attempted == 1 and result.probe_limit_reached


def test_blank_preserved():
    raw = " \t\n"
    result = analyze_sentence(raw)
    assert result.paths[0].spans == () and result.alternatives == ()
    assert reconstruct(result, []) == raw


@pytest.mark.parametrize("kwargs", [
    {"max_paths": 0}, {"max_paths": 33}, {"max_probes": 0},
    {"max_candidates": 129}, {"cost_delta": -1}, {"cost_delta": float("nan")},
    {"profile": "legacy"}, {"format_locale": "unknown"},
])
def test_validation(kwargs):
    with pytest.raises(ValueError):
        analyze_sentence("25", **kwargs)


def test_input_limit():
    with pytest.raises(ValueError):
        analyze_sentence("x" * 4097)


@pytest.mark.parametrize(("raw", "locale", "expected"), [
    ("2:30", None, ("time", "duration")), ("25", None, ("cardinal", "digit")),
    ("1 250", None, ("cardinal", "digit")), ("3/4", None, ("fraction",)),
    ("3/4", "en-US", ("fraction", "date")), ("ABC", None, ()),
    ("150 грн 125 коп.", None, ()), ("A25", None, ()),
])
def test_shortlist(raw, locale, expected):
    assert _shortlist(raw, locale) == expected


def _synthetic():
    raw = "😀  (25)\tі  5 кг."
    spans = (Span(4, 6, "25", "CARDINAL", "hypothesis", "integer", "(", ")"),
             Span(11, 15, "5 кг", "MEASURE", "hypothesis", "value", "", "."),
             Span(4, 15, "25)\tі  5 кг", "MEASURE", "hypothesis", "value"))
    alts = tuple(Alternative(i, s, None, (Candidate(t, 0),), (), "test", False)
                 for i, (s, t) in enumerate(zip(spans, ("двадцять п’ять", "п’ять кілограмів", "інше"))))
    return AnalysisResult(raw, "strict", None, (), alts, False, False, 0, 0)


def test_exact_reconstruction():
    result = _synthetic()
    assert reconstruct(result, [Choice(1), Choice(0)]) == (
        "😀  (двадцять п’ять)\tі  п’ять кілограмів.")
    assert reconstruct(result, []) == result.text


@pytest.mark.parametrize("choices", [
    [Choice(0), Choice(2)], [Choice(0), Choice(0)], [Choice(99)],
    [Choice(0, -1)], [Choice(0, 1)],
])
def test_invalid_selection(choices):
    with pytest.raises(ValueError):
        reconstruct(_synthetic(), choices)


def test_dual_dot_reconstruction():
    result = analyze_sentence("і т. д.")
    alt = _matching(result, "т. д.", "ABBREVIATION")[0]
    assert reconstruct(result, [Choice(alt.alternative_id)]) == "і так далі."
    assert reconstruct(result, [Choice(alt.alternative_id)], preserve_dual_dot=False) == "і так далі"


def test_preserve_unselected_context():
    result = analyze_sentence("  Маю (25).  ")
    alt = _matching(result, "25", "CARDINAL")[0]
    assert reconstruct(result, [Choice(alt.alternative_id)]) == "  Маю (двадцять п’ять).  "


@pytest.mark.parametrize("raw,kind", [("50 коп.", "MONEY"), ("4 бер.", "DATE")])
def test_final_unit_dot(raw, kind):
    result = analyze_sentence(raw)
    alt = _matching(result, raw, kind)[0]
    choices = [Choice(alt.alternative_id)]
    spoken = alt.candidates[0].text
    assert reconstruct(result, choices) == spoken + "."
    assert reconstruct(result, choices, preserve_dual_dot=False) == spoken
    assert reconstruct(result, []) == raw
    middle = analyze_sentence(raw + " за одиницю.")
    selected = _matching(middle, raw, kind)[0]
    assert reconstruct(middle, [Choice(selected.alternative_id)]) == spoken + " за одиницю."
