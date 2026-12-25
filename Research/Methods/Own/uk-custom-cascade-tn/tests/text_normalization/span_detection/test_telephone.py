import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    DetectionInput,
    ExecutionStatus,
    create_default_detector,
)


@pytest.fixture(scope="module")
def detector():
    return create_default_detector()


def _detect(detector, source, **kwargs):
    result = detector.detect(DetectionInput(source, **kwargs))
    assert result.status is ExecutionStatus.SUCCESS
    assert result.source_text == source
    assert result.graph.validate().valid
    return result


def _forms(candidate):
    return {item.attributes["form"] for item in candidate.hypotheses if item.is_candidate}


@pytest.mark.parametrize(
    ("body", "form"),
    (
        ("+380 67 123 45 67", "telephone_groups"),
        ("(044) 123-45-67", "telephone_groups"),
        ("(044)1234567", "telephone_groups"),
        ("0800 500 500", "telephone_groups"),
        ("+1-202-555-0147", "telephone_groups"),
        ("+380(99)876-54-33", "telephone_groups"),
        ("+44 (0)20 7946 0024", "telephone_groups"),
        ("+49 30123456", "telephone_groups"),
        ("00 49 30 1234 5678", "telephone_groups"),
        ("011 44 20 7946 0020", "telephone_groups"),
        ("020\u00a07946\u202f0019", "telephone_groups"),
        ("202 555 0147", "telephone_groups"),
        ("555-0147", "telephone_groups"),
        ("032‑001‑20‑03", "telephone_groups"),
        ("00-01", "telephone_groups"),
        ("202.555.0102", "telephone_groups"),
        ("(044) 123-45-67 доб. 007", "telephone_extension"),
        ("1234 дод.002", "telephone_extension"),
        ("12-34 доб. 00", "telephone_extension"),
        ("+44 20 7946 0022 EXT\u00a0007", "telephone_extension"),
        ("+1-202-555-0147x007", "telephone_extension"),
        ("tel:+1-202-555-0147;ext=007", "telephone_uri"),
        ("TEL:+380671234567", "telephone_uri"),
        ("tel:+1(202)555-0107", "telephone_uri"),
        ("tel:0147;phone-context=example.com", "telephone_uri"),
        ("tel:007;phone-context=+38044;ext=000", "telephone_uri"),
    ),
)
def test_telephone_exact_source_boundaries(detector, body, form):
    prefix = "☎ Зателефонуйте «"
    result = _detect(detector, f"{prefix}{body}», далі.")
    candidate = next(c for c in result.get_candidates() if c.text == body)
    assert (candidate.start, candidate.end) == (len(prefix), len(prefix) + len(body))
    assert form in _forms(candidate)
    if form == "telephone_uri":
        assert [c.text for c in result.get_candidates() if form in _forms(c)] == [body]


@pytest.mark.parametrize(
    "source",
    (
        "1 2 3 4 5 6 7 8 9",
        "10 20 30 40",
        "123 456 789",
        "2026 123 456",
        "01 02 2026",
        "12.05.2026",
        "202 555\n0147",
        "+44 20\n7946 0024",
        "+1 2 3",
        "+1234567890123456",
        "(044 123-45",
        "12-345-",
        "12-345--6789",
        "12 34 ext. 007",
        "N555-0147",
        "tel: +1-202-555-0147",
        "tel:+1 202 555 0147",
        "tel:+1-202-555-0147;ext=",
        "tel:+1-202-555-0147;ext=٠٠٧",
        "tel:1234",
    ),
)
def test_telephone_near_misses(detector, source):
    result = _detect(detector, source)
    for candidate in result.get_candidates():
        if candidate.text == source:
            assert not any(form.startswith("telephone_") for form in _forms(candidate))
        assert "telephone_uri" not in _forms(candidate)


def test_competing_numeric_and_identifier_hypotheses_remain(detector):
    source = "080 500 500; 555-0147; N555-0147; 123 456 789"
    result = _detect(detector, source)
    by_text = {
        c.text: _forms(c) for c in result.get_candidates() if c.start == source.index(c.text)
    }
    assert {"grouped", "leading_zero_sequence", "telephone_groups"} <= by_text["080 500 500"]
    assert {"numeric_range", "telephone_groups"} <= by_text["555-0147"]
    assert "numbered_identifier" in by_text["N555-0147"]
    assert by_text["123 456 789"] == {"grouped"}


def test_unrelated_whitespace_numbers_do_not_build_telephone_prefixes(detector):
    result = _detect(detector, "1 2 3 4 5 6 7 8 9")
    assert not any(
        item.attributes["form"] == "telephone_groups" for item in result.graph.derivations.values()
    )


def test_graph_keeps_numeric_and_uri_parameter_provenance(detector):
    source = "tel:+1(202)555-0147;ext=007"
    result = _detect(detector, source)
    candidate = next(c for c in result.get_candidates() if c.text == source)
    (root,) = (item for item in candidate.hypotheses if item.is_candidate)
    assert root.rule_id == "common.telephone_uri_extension"
    children = result.graph.get_children(candidate.id, derivation_id=root.derivation_id)
    assert [source[node.start : node.end] for node in children] == [
        "tel:+1(202)555-0147",
        ";",
        "ext",
        "=",
        "007",
    ]
    derivations = result.graph.derivations.values()
    assert any(
        item.rule_id == "common.telephone_uri_prefix" and not item.is_candidate
        for item in derivations
    )
    assert any(
        item.rule_id == "common.telephone_area" and item.is_composable and not item.is_candidate
        for item in derivations
    )
    assert any(item.rule_id == "common.signed_number" for item in derivations)


def test_graph_reuses_selected_delimited_pair(detector):
    result = _detect(detector, "001-20-03")
    candidate = next(c for c in result.get_candidates() if c.text == "001-20-03")
    assert any(
        hypothesis.rule_id == "common.telephone_groups_delimiter"
        and any(
            selected is not None and result.graph.get_derivation(selected).rule_id == "common.range"
            for selected in hypothesis.child_derivation_ids
        )
        for hypothesis in result.graph.get_derivations(candidate.id)
    )


@pytest.mark.parametrize(
    "constraints", ({"hard_boundaries": (8,)}, {"protected_ranges": ((8, 9),)})
)
def test_telephone_respects_input_boundaries(detector, constraints):
    result = _detect(detector, "+380 67 123 45 67", **constraints)
    assert all(
        not (candidate.start < 8 < candidate.end and "telephone_groups" in _forms(candidate))
        for candidate in result.get_candidates()
    )
