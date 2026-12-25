from types import SimpleNamespace

import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    DetectionConfig,
    DetectionInput,
    ExecutionStatus,
    NodeType,
    create_default_detector,
)
from uk_custom_cascade_tn.normalization.span_detection.catalog_rules.connectors import (
    _HYPHEN,
    _NUMERIC_SIGN,
    _RANGE_DASH,
    _all_whitespace,
    _attached_both,
    _attached_left,
    _attached_right,
    _horizontal_or_tight,
    _matching_delimiters,
)


@pytest.mark.parametrize(
    ("glyph", "hyphen", "range_dash", "sign"),
    (
        ("-", True, True, True),
        ("–", False, True, False),
        ("−", False, False, True),
        ("—", False, False, False),
        ("‐", False, False, False),
        ("‑", False, False, False),
    ),
)
def test_connector_matchers_use_exact_glyphs(glyph, hyphen, range_dash, sign):
    for matcher, accepted in zip((_HYPHEN, _RANGE_DASH, _NUMERIC_SIGN), (hyphen, range_dash, sign)):
        assert matcher.types == {NodeType.SYMBOL}
        assert (
            all(
                condition.evaluate(SimpleNamespace(surface=lambda: glyph))
                for condition in matcher.conditions
            )
            is accepted
        )


@pytest.mark.parametrize(
    ("gaps", "left", "right", "spaced"),
    (
        (("", ""), True, True, False),
        (("", " "), True, False, False),
        (("\t", ""), False, True, False),
        (("\u00a0", "\u202f"), False, False, True),
        ((" ", "\u200b"), False, False, False),
    ),
)
def test_attachment_policies_check_each_side(gaps, left, right, spaced):
    context = SimpleNamespace(gap=gaps.__getitem__, operands=(None, None, None))
    assert _attached_left(1)(context) is left
    assert _attached_right(1)(context) is right
    assert _attached_both(1)(context) is (left and right)
    assert _all_whitespace(context) is spaced


@pytest.mark.parametrize(
    ("gap", "expected"),
    (("", True), (" \t\u00a0\u202f", True), ("\n", False), ("\u2028", False), ("\u200b", False)),
)
def test_horizontal_or_tight_gap(gap, expected):
    assert _horizontal_or_tight(gap) is expected


@pytest.mark.parametrize(("closer", "expected"), (("]", True), (")", False)))
def test_pair_condition_matches_the_specific_closer(closer, expected):
    context = SimpleNamespace(surface=("[", "expression", closer).__getitem__)
    assert _matching_delimiters({"[": "]", "(": ")"})(context) is expected


def _full_rules(data, config=None):
    detector = create_default_detector()
    result = detector.detect(data) if config is None else detector.detect(data, config)
    assert result.status is ExecutionStatus.SUCCESS
    assert result.source_text == data.text
    assert result.graph.validate().valid
    return {
        hypothesis.rule_id
        for candidate in result.get_candidates()
        if (candidate.start, candidate.end) == (0, len(data.text))
        for hypothesis in candidate.hypotheses
        if hypothesis.is_candidate
    }


@pytest.mark.parametrize(
    ("text", "rule", "accepted"),
    (
        ("3–5", "common.range", True),
        ("3 − 5", "common.range", False),
        ("3 − 5", "common.math_binary", True),
        ("3—5", "common.range", False),
        ("3‑5", "common.range", False),
        ("3:15 — 4:00", "common.colon_range", True),
        ("3 : 15", "common.colon_pair", True),
        ("−5", "common.signed_number", True),
        ("− 5", "common.signed_number", False),
        ("–5", "common.signed_number", False),
        (".5", "common.leading_decimal", True),
        (". 5", "common.leading_decimal", False),
        ("3.5", "common.dot_decimal", True),
        ("3 .5", "common.dot_decimal", False),
        ("3,5", "common.decimal", True),
        ("3, 5", "common.decimal", False),
        ("1_250", "common.group_punctuated_pair", True),
        ("1_ 250", "common.group_punctuated_pair", False),
        ("1\u202f250", "common.group_pair", True),
        ("1\n250", "common.group_pair", False),
        ("3 ⁄ 5", "common.slash_fraction", True),
        ("ABC-123", "common.short_model_code", True),
        ("ABC ‑123", "common.short_model_code", False),
        ("ABC- 123", "common.short_model_code", False),
        ("ABC‐123", "common.short_model_code", False),
        ("№ 12/34", "common.numbered_identifier_extend", True),
        ("№ 12 /34", "common.numbered_identifier_extend", False),
        ("45 хв.", "uk.dotted_duration_unit", True),
        ("45хв.", "uk.dotted_duration_unit", True),
        ("45 хв .", "uk.dotted_duration_unit", False),
        ("45 %", "common.percent", True),
        ("7²", "common.math_superscript", True),
        ("7 ²", "common.math_superscript", False),
        ("[ 2 + 3 ]", "common.math_group", True),
        ("{2 + 3}", "common.math_group", True),
        ("[2 + 3)", "common.math_group", False),
    ),
)
def test_connector_policy_in_existing_rules(text, rule, accepted):
    assert (rule in _full_rules(DetectionInput(text))) is accepted


@pytest.mark.parametrize(
    ("text", "rules"),
    (
        ("1,250", {"common.decimal", "common.group_punctuated_pair"}),
        ("3 - 5", {"common.range", "common.math_binary"}),
        ("12/3", {"common.slash_fraction"}),
        ("12/ 3", {"common.slash_fraction", "common.math_binary"}),
        ("12 /3", {"common.slash_fraction", "common.math_binary"}),
        ("слово _ слово", set()),
    ),
)
def test_connector_roles_keep_competing_hypotheses(text, rules):
    assert _full_rules(DetectionInput(text)) == rules


@pytest.mark.parametrize(
    ("text", "point", "protected", "rule"),
    (
        ("−5", 1, (0, 1), "common.signed_number"),
        ("ABC-123", 4, (3, 4), "common.short_model_code"),
        ("1\t250", 1, (1, 2), "common.group_pair"),
        ("[2 + 3]", 6, (0, 1), "common.math_group"),
        ("45 хв.", 5, (5, 6), "uk.dotted_duration_unit"),
    ),
)
def test_connector_rules_respect_hard_boundaries_and_protected_ranges(text, point, protected, rule):
    assert rule in _full_rules(DetectionInput(text))
    assert rule not in _full_rules(DetectionInput(text, hard_boundaries=(point,)))
    assert rule not in _full_rules(DetectionInput(text, protected_ranges=(protected,)))


def test_grouping_whitespace_remains_subject_to_configured_boundaries():
    assert "common.group_pair" in _full_rules(
        DetectionInput("1\n250"), DetectionConfig(hard_boundary_chars=())
    )
