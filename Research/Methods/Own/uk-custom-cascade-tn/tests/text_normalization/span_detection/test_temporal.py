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


def _forms(result, start, end):
    return {
        item.attributes["form"]
        for candidate in result.get_candidates()
        if (candidate.start, candidate.end) == (start, end)
        for item in candidate.hypotheses
        if item.is_candidate
    }


@pytest.mark.parametrize(
    ("body", "forms"),
    (
        ("12.05.2026", {"numeric_date", "numeric_field_sequence"}),
        ("2026/12/09", {"numeric_date", "numeric_field_sequence"}),
        ("09-12-2026", {"numeric_field_sequence"}),
        ("2026-12-09", {"numeric_field_sequence", "math_expression"}),
        ("2026-99-99", {"numeric_field_sequence"}),
        ("31 ЛЮТОГО", {"lexical_date"}),
        ("1 грудня", {"lexical_date"}),
        ("3 лютого 2031", {"lexical_date"}),
        ("1–3 грудня 2026 р.", {"lexical_date"}),
        ("2025 році", {"year_expression", "duration_part"}),
        ("2024–2025 роках", {"year_expression", "duration_part"}),
        ("2026 р.", {"year_expression", "duration_part"}),
        ("12/05/2026–13/05/2026", {"date_range"}),
        ("2026-12-09 — 2026-12-10", {"date_range"}),
        ("3 липня–6 серпня", {"date_range"}),
        ("14:30", {"colon_fields"}),
        ("08:35–14:30", {"colon_range"}),
        ("T14:30", {"iso_time"}),
        ("T14:30–T15:30", {"colon_range"}),
        ("00:01:02:03", {"colon_fields"}),
        ("3 днями", {"duration_part"}),
        ("2 год 30 хв", {"duration"}),
        ("3 днями 2 годинами", {"duration"}),
        ("36 хв–2 год", {"duration_range"}),
        ("UTC+02:00", {"timezone"}),
        ("GMT−05:00", {"timezone"}),
        ("9:25 UTC+02:00", {"zoned_time"}),
        ("2026-12-09T14:30", {"iso_datetime"}),
        ("2026-12-09T14:30Z", {"iso_datetime"}),
        ("2026-12-09T14:30:00.125+02:00", {"iso_datetime"}),
        ("2026-12-09T14:30Z–2026-12-09T15:30Z", {"date_range"}),
    ),
)
def test_temporal_exact_source_spans(detector, body, forms):
    prefix = "Запис «"
    result = _detect(detector, f"{prefix}{body}», далі.")
    assert forms <= _forms(result, len(prefix), len(prefix) + len(body))


@pytest.mark.parametrize(
    ("source", "form"),
    (
        ("2026-12/09", "numeric_field_sequence"),
        ("2026 - 12 - 09", "numeric_field_sequence"),
        ("1\nгрудня", "lexical_date"),
        ("125 грудня", "lexical_date"),
        ("1 грудня 2026 2027", "lexical_date"),
        ("1 грудня 2026–2027 роках", "lexical_date"),
        ("25 році", "year_expression"),
        ("2025 року.", "year_expression"),
        ("T 14:30", "iso_time"),
        ("AT14:30", "iso_time"),
        ("T14:30:00:00", "iso_time"),
        ("00:01:02:03:04", "colon_fields"),
        ("UTC +02:00", "timezone"),
        ("UTC+2:00", "timezone"),
        ("UTC+02:00:00", "timezone"),
        ("ABC+02:00", "timezone"),
        ("2 хв 3 год", "duration"),
    ),
)
def test_temporal_rejects_incomplete_or_unrelated_structures(detector, source, form):
    result = _detect(detector, source)
    assert form not in _forms(result, 0, len(source))


def test_utc_offset_is_an_intermediate_with_selected_colon_provenance(detector):
    source = "UTC+02:00"
    result = _detect(detector, source)
    graph = result.graph
    full = next(candidate for candidate in result.get_candidates() if candidate.text == source)
    (zone,) = graph.get_derivations(full.id)
    offset = graph.get_derivation(zone.child_derivation_ids[1])
    assert offset.attributes["form"] == "utc_offset"
    assert not offset.is_candidate and offset.is_composable
    clock = graph.get_derivation(offset.child_derivation_ids[1])
    assert clock.rule_id == "common.colon_pair"
    assert graph.get_surface(clock.parent_id) == "02:00"


def test_calendar_keeps_range_and_identifier_alternatives(detector):
    date = _detect(detector, "AB-2026-12-09")
    assert "identifier" in _forms(date, 0, len("AB-2026"))
    assert "numeric_field_sequence" in _forms(date, 3, len("AB-2026-12-09"))
    day_range = _detect(detector, "1–3 грудня")
    assert "numeric_range" in _forms(day_range, 0, 3)


def test_calendar_does_not_cross_protected_text(detector):
    source = "2026-12-09T14:30"
    result = _detect(detector, source, protected_ranges=((10, 11),))
    assert "iso_datetime" not in _forms(result, 0, len(source))
    assert "numeric_field_sequence" in _forms(result, 0, 10)
