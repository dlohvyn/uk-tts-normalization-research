import pytest

from uk_custom_cascade_tn.normalization.span_detection import DetectionInput, create_default_detector


def _detect(data):
    result = create_default_detector().detect(data)
    assert result.source_text == data.text
    assert result.graph.validate().valid
    return result


def _at(result, start, end):
    return next(
        (item for item in result.get_candidates() if (item.start, item.end) == (start, end)),
        None,
    )


@pytest.mark.parametrize(
    ("surface", "rule"),
    (
        ("AB-123-CD", "hyphenated_identifier"),
        ("ISO-9001", "short_model_code"),
        ("GH-042", "short_model_code"),
        ("СУ-27", "short_model_code"),
        ("АB-123-СД", "hyphenated_identifier"),
        ("АB_123", "underscored_identifier"),
        ("АB-123C", "connected_identifier_suffix"),
        ("A320", "compact_identifier"),
        ("ПР320", "compact_identifier"),
        ("H2O", "compact_identifier_suffix"),
        ("B2B", "compact_identifier_suffix"),
        ("R2D2", "compact_identifier_suffix"),
        ("v1.2.3", "version_field"),
        ("v.1.2.3", "version_field"),
        ("№0048", "numbered_identifier"),
    ),
)
def test_identifier_paths_keep_offsets(surface, rule):
    prefix = "Код "
    result = _detect(DetectionInput(f"{prefix}{surface}; далі"))
    candidate = _at(result, len(prefix), len(prefix) + len(surface))
    assert candidate.text == surface
    assert f"common.{rule}" in {item.rule_id for item in candidate.hypotheses}


def test_alphanumeric_identifier_selects_the_intermediate_fragment():
    result = _detect(DetectionInput("H2O"))
    full = _at(result, 0, 3)
    (derivation,) = result.graph.get_derivations(full.id)
    child = result.graph.get_derivation(derivation.child_derivation_ids[1])
    assert child.attributes["form"] == "identifier_fragment"
    assert child.rule_id == "common.identifier_digit_label"
    assert not child.is_candidate
    assert child.is_composable
    assert result.graph.get_surface(child.parent_id) == "2O"
    assert _at(result, 0, 2) is None


@pytest.mark.parametrize(
    "data",
    (
        DetectionInput("A2B", hard_boundaries=(2,)),
        DetectionInput("A2B", protected_ranges=((2, 3),)),
    ),
)
def test_compact_run_ends_at_a_hard_or_protected_boundary(data):
    result = _detect(data)
    assert _at(result, 0, 3) is None
    assert "common.compact_identifier" in {item.rule_id for item in _at(result, 0, 2).hypotheses}


@pytest.mark.parametrize(
    ("text", "calendar"),
    (
        ("2026/12/09", True),
        ("9/12/2026", True),
        ("2026.12.09", True),
        ("09.12.2026", True),
        ("00.12.2026", False),
        ("32.05.2026", False),
        ("2026/13/09", False),
    ),
)
def test_date_shaped_fields_keep_neutral_and_optional_calendar_hypotheses(text, calendar):
    result = _detect(DetectionInput(text))
    full = _at(result, 0, len(text))
    forms = {item.attributes["form"] for item in full.hypotheses}
    assert "numeric_field_sequence" in forms
    assert ("numeric_date" in forms) is calendar
    if "/" in text:
        assert "math_expression" in forms
    derivation = next(
        item
        for item in result.graph.get_derivations(full.id)
        if item.rule_id == "common.numeric_field_sequence"
    )
    pair = result.graph.get_derivation(derivation.child_derivation_ids[0])
    assert pair.attributes["form"] == ("slash_pair" if "/" in text else "dot_pair")
    assert not pair.is_candidate
    if "/" in text:
        pair_candidate = _at(result, 0, result.graph.get_node(pair.parent_id).end)
        assert "common.slash_fraction" in {item.rule_id for item in pair_candidate.hypotheses}


@pytest.mark.parametrize(
    ("text", "outer_form"),
    (("№2026/12/09", "numbered_identifier"), ("v2026.12.09", "dotted_version")),
)
def test_identifier_and_neutral_fields_can_overlap(text, outer_form):
    result = _detect(DetectionInput(text))
    assert outer_form in {item.attributes["form"] for item in _at(result, 0, len(text)).hypotheses}
    assert {"numeric_date", "numeric_field_sequence"} <= {
        item.attributes["form"] for item in _at(result, 1, len(text)).hypotheses
    }


@pytest.mark.parametrize(
    "text",
    (
        "слово-123",
        "КОМПАНІЯ42",
        "Тест_123",
        "ABC слова",
        "ABС-XYZ",
        "ТАК-НІ",
        "Γ-123",
        "AB _123",
        "АB_ 123",
        "AB–123",
        "H2 O",
        "v. 1.2.3",
        "2026/12.09",
        "2026 /12/09",
        "2026//12/09",
        "1.2.3",
    ),
)
def test_identifier_and_field_patterns_reject_ordinary_text_and_near_misses(text):
    candidate = _at(_detect(DetectionInput(text)), 0, len(text))
    if candidate is not None:
        assert {item.attributes["form"] for item in candidate.hypotheses} == {"math_expression"}


@pytest.mark.parametrize("text", ("B2B", "АB_123", "2026/12/09"))
def test_identifier_and_field_composition_respects_boundaries(text):
    assert _at(_detect(DetectionInput(text, hard_boundaries=(1,))), 0, len(text)) is None
    assert _at(_detect(DetectionInput(text, protected_ranges=((1, 2),))), 0, len(text)) is None
