import re
from pathlib import Path

import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    AnchorType,
    DetectionInput,
    ExecutionStatus,
    LanguageSpan,
    NodeType,
    TerminationReason,
    create_default_detector,
)
from uk_custom_cascade_tn.normalization.span_detection.catalog import default_registries


def test_rule_catalog_audit_lists_every_registered_builtin_rule():
    repository_root = Path(__file__).resolve().parents[3]
    audit = (repository_root / "docs/span_detection/RULE-CATALOG-AUDIT.md").read_text(
        encoding="utf-8"
    )
    anchors_section = audit.split("## Built-in anchor inventory", 1)[1].split(
        "## Built-in composition inventory", 1
    )[0]
    compositions_section = audit.split("## Built-in composition inventory", 1)[1].split(
        "## Structural form and dependency map", 1
    )[0]
    documented_anchors = set(
        re.findall(r"^\| ([\w.]+) / (?:common|uk) \|", anchors_section, re.MULTILINE)
    )
    documented_compositions = set(
        re.findall(r"^\| ([\w.]+) / (?:common|uk|en) \|", compositions_section, re.MULTILINE)
    )
    rules, _, _ = default_registries()

    assert documented_anchors == {rule.id for rule in rules.get_anchor_rules()}
    assert documented_compositions == {rule.id for rule in rules.get_composition_rules()}


def _quoted_literals(result):
    return [
        candidate
        for candidate in result.get_candidates()
        if any(
            anchor.rule_id == "common.quoted_literal_single" for anchor in candidate.anchor_matches
        )
        or any(item.rule_id == "common.quoted_literal_join" for item in candidate.hypotheses)
    ]


@pytest.mark.parametrize(
    ("opening", "literal", "closing"),
    (
        ("«", "?", "»"),
        ("“", "?!", "”"),
        ('"', "#", '"'),
        ("«", "👍🏽", "»"),
        ("«", "👩‍💻", "»"),
        ("«", "🏳️‍🌈", "»"),
        ("«", "🇺🇦", "»"),
        ("«", "1️⃣", "»"),
        ("«", "#1️⃣", "»"),
        ("«", "«»“”", "»"),
        ("«", "»", "»"),
        ("«", "'’ʼ", "»"),
    ),
)
def test_quoted_literal_covers_the_entire_payload(opening, literal, closing):
    prefix = "Введіть "
    text = f"{prefix}{opening}{literal}{closing}."
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    (candidate,) = _quoted_literals(result)
    start = len(prefix) + 1
    assert (candidate.text, candidate.start, candidate.end) == (
        literal,
        start,
        start + len(literal),
    )
    assert result.graph.contains_anchor(candidate.id)
    assert result.graph.validate().valid
    if len(literal) > 1:
        (derivation,) = result.graph.get_derivations(candidate.id)
        assert derivation.rule_id == "common.quoted_literal_join"
        assert (
            "".join(
                result.graph.get_surface(node.id)
                for node in result.graph.get_children(
                    candidate.id,
                    derivation_id=derivation.id,
                )
            )
            == literal
        )


def test_adjacent_quote_groups_keep_separate_payloads():
    text = "Введіть «#»,«@» і «!»«?»."
    assert [
        item.text
        for item in _quoted_literals(create_default_detector().detect(DetectionInput(text)))
    ] == ["#", "@", "!", "?"]


@pytest.mark.parametrize(
    "data",
    (
        DetectionInput("Ви готові?!"),
        DetectionInput("Дякую 😊."),
        DetectionInput("Введіть «42»."),
        DetectionInput("Введіть «слово!»."),
        DetectionInput('Введіть "слово"?"далі".'),
        DetectionInput("Введіть «😊”."),
        DetectionInput("«»«»"),
        DetectionInput("«\u0301»"),
        DetectionInput("«👩‍💻»", hard_boundaries=(2,)),
        DetectionInput("«👍🏽»", protected_ranges=((2, 3),)),
        DetectionInput("«?»", hard_boundaries=(1,)),
    ),
)
def test_quoted_literals_require_complete_payload_and_quote_context(data):
    result = create_default_detector().detect(data)
    assert result.status is ExecutionStatus.SUCCESS
    assert _quoted_literals(result) == []


@pytest.mark.parametrize("initials", ("О. М.", "J.K.", "О.\u00a0М.\tП.", "Ї.\u202fЄ."))
def test_dotted_initials_exclude_the_surname(initials):
    prefix = "Автор "
    result = create_default_detector().detect(DetectionInput(f"{prefix}{initials} Коваль."))
    assert result.status is ExecutionStatus.SUCCESS
    (group,) = [
        candidate
        for candidate in result.get_candidates()
        if any(item.rule_id == "common.initials_join" for item in candidate.hypotheses)
    ]
    assert group.text == initials
    assert (group.start, group.end) == (len(prefix), len(prefix) + len(initials))
    (derivation,) = result.graph.get_derivations(group.id)
    assert derivation.rule_id == "common.initials_join"
    assert all(selected is not None for selected in derivation.child_derivation_ids)
    assert result.graph.validate().valid


def test_initials_run_ends_at_hard_boundary():
    result = create_default_detector().detect(DetectionInput("А.Б.В.", hard_boundaries=(4,)))
    (group,) = [
        candidate
        for candidate in result.get_candidates()
        if any(item.rule_id == "common.initials_join" for item in candidate.hypotheses)
    ]
    assert group.text == "А.Б."
    assert result.graph.validate().valid


@pytest.mark.parametrize(
    "data",
    (
        DetectionInput("О. Коваль"),
        DetectionInput("О . М. Коваль"),
        DetectionInput("О. м. Коваль"),
        DetectionInput("О. М Коваль"),
        DetectionInput("О.\nМ. Коваль"),
        DetectionInput("О. М. Коваль", hard_boundaries=(3,)),
        DetectionInput("О. М. Коваль", protected_ranges=((3, 5),)),
    ),
)
def test_initials_require_two_complete_dotted_letters_in_one_region(data):
    result = create_default_detector().detect(data)
    assert result.status is ExecutionStatus.SUCCESS
    assert all(
        item.rule_id != "common.initials_join"
        for candidate in result.get_candidates()
        for item in candidate.hypotheses
    )


@pytest.mark.parametrize(
    ("source", "expected"),
    (
        ("250", "250"),
        ("12,50", "12,50"),
        ("1\u202f250\u00a0000", "1\u202f250\u00a0000"),
        ("12.05.2026", "12.05.2026"),
        ("10–15", "10–15"),
        ("12,50 кг", "12,50 кг"),
        ("250 грн", "250 грн"),
        ("ЗСУ, ВМС і МОН", "ВМС"),
        ("AB-123-CD", "AB-123-CD"),
        ("user.name@example.com", "user.name@example.com"),
        ("½ кг", "½ кг"),
    ),
)
def test_catalog_example_in_context(source, expected):
    text = f"Ось {source}."
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    candidate = next(item for item in result.get_candidates() if item.text == expected)
    start = text.index(expected)
    assert (candidate.start, candidate.end) == (start, start + len(expected))
    assert result.tokens[candidate.token_start].start == candidate.start
    assert result.tokens[candidate.token_end - 1].end == candidate.end
    assert result.graph.validate().valid


def test_overlap_and_alternative_date_provenance():
    result = create_default_detector().detect(DetectionInput("12.05.2026"))
    assert result.candidate_ids == tuple(candidate.id for candidate in result.get_candidates())
    full, *nested = result.get_candidates()
    assert full.text == "12.05.2026"
    assert [candidate.text for candidate in nested] == ["12", "05", "2026"]
    rule_ids = [item.rule_id for item in full.hypotheses]
    assert "common.numeric_field_sequence" in rule_ids
    assert [rule_id for rule_id in rule_ids if rule_id.startswith("common.date_")] == [
        "common.date_direct",
        "common.date_left_pair",
        "common.date_right_pair",
    ]
    derivations = result.graph.get_derivations(full.id)
    assert [item.depth for item in derivations] == [1, 2, 2, 2]
    for item in derivations[1:]:
        (child,) = [ref for ref in item.child_derivation_ids if ref is not None]
        assert result.graph.get_derivation(child).rule_id == "common.dot_pair"
    left_pair = next(
        node
        for node in result.graph.nodes.values()
        if node.start == 0 and node.end == 5 and node.type is NodeType.SEQUENCE
    )
    assert {item.rule_id for item in result.graph.get_derivations(left_pair.id)} >= {
        "common.dot_pair",
        "common.dot_decimal_hypothesis",
    }
    assert not left_pair.is_candidate


@pytest.mark.parametrize(
    ("numeric_range", "upper", "unit"), (("10-15", "15", "кг"), ("2,5–3,5", "3,5", "см"))
)
def test_measurement_uses_selected_numeric_range(numeric_range, upper, unit):
    measurement = f"{numeric_range} {unit}"
    text = f"Маса {measurement}."
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    candidates = {candidate.text: candidate for candidate in result.get_candidates()}
    full = candidates[measurement]
    start = text.index(measurement)
    assert (full.start, full.end) == (start, start + len(measurement))
    assert f"{upper} {unit}" in candidates

    graph = result.graph
    derivations = graph.get_derivations(full.id)
    derivation = next(item for item in derivations if item.rule_id == "uk.measurement")
    assert "uk.quantity_range_unit" in {item.rule_id for item in derivations}
    assert derivation.rule_id == "uk.measurement"
    assert [graph.get_surface(child) for child in derivation.child_ids] == [numeric_range, unit]
    range_id, unit_id = derivation.child_derivation_ids
    selected_range = graph.get_derivation(range_id)
    assert selected_range.parent_id == candidates[numeric_range].id
    assert selected_range.attributes["form"] == "numeric_range"
    assert unit_id is None
    assert graph.validate().valid


@pytest.mark.parametrize("identifier", ("ABC-XYZ", "LMN-PQR"))
def test_letter_identifier_uses_secondary_anchors(identifier):
    text = f"Код {identifier}."
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    (candidate,) = result.get_candidates()
    assert (candidate.text, candidate.start, candidate.end) == (
        identifier,
        text.index(identifier),
        len(text) - 1,
    )
    graph = result.graph
    (derivation,) = graph.get_derivations(candidate.id)
    assert derivation.rule_id == "common.hyphenated_letter_identifier"
    assert derivation.attributes["form"] == "identifier"
    left, hyphen, right = graph.get_children(candidate.id, derivation_id=derivation.id)
    assert graph.get_surface(left.id) == identifier.split("-")[0]
    assert graph.get_surface(hyphen.id) == "-"
    assert graph.get_surface(right.id) == identifier.split("-")[1]
    assert left.anchor_type is right.anchor_type is AnchorType.SECONDARY
    assert graph.contains_anchor(candidate.id)
    assert graph.validate().valid


@pytest.mark.parametrize(
    "text", ("10-15 грн", "10-15 яблук", "abc-xyz", "ABC - XYZ", "ABC–XYZ", "ABС-XYZ")
)
def test_new_catalog_rules_reject_near_misses(text):
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    assert text not in {candidate.text for candidate in result.get_candidates()}


@pytest.mark.parametrize(
    ("surface", "rule_id"),
    (
        ("13 ⁄ 16", "common.slash_fraction"),
        ("7 3/8", "common.mixed_slash_fraction"),
        ("3¾", "common.mixed_glyph_fraction"),
        ("−13/16", "common.signed_number"),
        ("−5–−2", "common.range"),
        ("00 42", "common.leading_zero_pair"),
        (".5", "common.leading_decimal"),
        (",5", "common.leading_decimal"),
        ("1_250", "common.group_punctuated_pair"),
        ("1,250,000", "common.group_punctuated_extend"),
        ("12,345.06", "common.grouped_decimal"),
        ("12.345,06", "common.grouped_decimal"),
        ("³⁄₄", "common.unicode_script_fraction"),
        ("¹²⁄₃₄", "common.unicode_script_fraction"),
        ("125:09.125", "common.colon_pair"),
        ("01:02:03", "common.colon_triple"),
        ("08:05–18:45", "common.colon_range"),
        ("3.14", "common.dot_decimal"),
        ("56 789,01", "common.grouped_decimal"),
        ("2–3 %", "common.percent"),
        ("(2 + 3) × 4", "common.math_binary"),
        ("z + 2 = 9", "common.math_extend"),
        ("7²", "common.math_superscript"),
        ("№ 37/22/19", "common.numbered_identifier_extend"),
        ("GH-042", "common.short_model_code"),
        ("v4.2.7", "common.version_field"),
        ("45 хв.", "uk.dotted_duration_unit"),
        ("2 год 15 хв 30 с", "uk.duration_extend"),
        ("35 хв–3 год", "uk.duration_range"),
        ("1 200-й", "uk.ordinal_suffix"),
        ("проф.", "uk.abbreviation_period"),
    ),
)
def test_ported_rule_creates_exact_candidate(surface, rule_id):
    text = f"Показник: {surface}; кінець."
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    candidate = next(item for item in result.get_candidates() if item.text == surface)
    start = text.index(surface)
    assert (candidate.start, candidate.end) == (start, start + len(surface))
    assert rule_id in {item.rule_id for item in candidate.hypotheses}
    assert result.graph.validate().valid


def test_arithmetic_chain_keeps_one_derivation_and_selected_children():
    text = " + ".join(["2"] * 12)
    result = create_default_detector().detect(DetectionInput(text))
    candidate = next(item for item in result.get_candidates() if item.text == text)
    (derivation,) = result.graph.get_derivations(candidate.id)
    assert derivation.rule_id == "common.math_extend"
    assert derivation.depth == 11
    child = result.graph.get_derivation(derivation.child_derivation_ids[0])
    assert child.rule_id == "common.math_extend"
    assert result.graph.validate().valid


def test_numeric_punctuation_keeps_grouping_and_decimal_hypotheses():
    text = "1,250 1.250.000 12,345.06 12.345,06 1,250.000"
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    candidates = {candidate.text: candidate for candidate in result.get_candidates()}

    ambiguous = candidates["1,250"]
    assert {item.rule_id for item in ambiguous.hypotheses}.issuperset(
        {"common.decimal", "common.group_punctuated_pair"}
    )
    dot_grouped = candidates["1.250.000"]
    assert "common.group_punctuated_extend" in {item.rule_id for item in dot_grouped.hypotheses}
    assert "common.grouped_decimal" in {item.rule_id for item in candidates["12,345.06"].hypotheses}
    assert "common.grouped_decimal" in {item.rule_id for item in candidates["12.345,06"].hypotheses}
    assert "common.grouped_decimal" in {item.rule_id for item in candidates["1,250.000"].hypotheses}
    assert result.graph.validate().valid


def test_dotted_decimal_hypotheses_are_not_suppressed_by_adjacent_fields():
    text = "1.2.3"
    result = create_default_detector().detect(DetectionInput(text))
    nodes = {
        (node.start, node.end): node
        for node in result.graph.nodes.values()
        if node.type is NodeType.SEQUENCE
    }

    for start, end in ((0, 3), (2, 5)):
        pair = nodes[start, end]
        assert {item.rule_id for item in result.graph.get_derivations(pair.id)} >= {
            "common.dot_pair",
            "common.dot_decimal_hypothesis",
        }
        assert not pair.is_candidate
    assert text not in {candidate.text for candidate in result.get_candidates()}
    assert result.graph.validate().valid


def test_slash_fraction_and_spaced_division_retain_competing_structures():
    detector = create_default_detector()
    fraction = detector.detect(DetectionInput("12/3"))
    division = detector.detect(DetectionInput("12 / 3"))
    fraction_candidate = next(item for item in fraction.get_candidates() if item.text == "12/3")
    division_candidate = next(item for item in division.get_candidates() if item.text == "12 / 3")

    assert {item.rule_id for item in fraction_candidate.hypotheses if item.is_candidate} == {
        "common.slash_fraction"
    }
    assert {item.rule_id for item in division_candidate.hypotheses} >= {
        "common.slash_fraction",
        "common.math_binary",
    }
    assert fraction.graph.validate().valid
    assert division.graph.validate().valid


@pytest.mark.parametrize("text", ("1,250,00", "1_25", "x.5", "1,23,4", "1,250 000"))
def test_numeric_structures_reject_malformed_or_attached_near_misses(text):
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    assert text not in {candidate.text for candidate in result.get_candidates()}


@pytest.mark.parametrize(
    "data",
    (
        DetectionInput("1 хв 2 хв"),
        DetectionInput("(2 + 3]"),
        DetectionInput("2 + 3", hard_boundaries=(3,)),
        DetectionInput("2 + 3", protected_ranges=((2, 3),)),
        DetectionInput("12//3"),
        DetectionInput("12 кг."),
    ),
)
def test_ported_rules_reject_invalid_compositions(data):
    result = create_default_detector().detect(data)
    assert result.status is ExecutionStatus.SUCCESS
    assert data.text not in {candidate.text for candidate in result.get_candidates()}


def test_negative_cases_and_explicit_protection():
    text = "32.05.2026; 12, 50; user@server; user @ example.com; 250 грн; 250 кг"
    start = text.index("250 грн")
    result = create_default_detector().detect(
        DetectionInput(text, protected_ranges=((start, start + 7),))
    )
    candidates = {candidate.text for candidate in result.get_candidates()}
    assert not candidates.intersection({"12, 50", "user@server", "user @ example.com", "250 грн"})
    assert "250 кг" in candidates
    assert all(
        not (candidate.start < start + 7 and candidate.end > start)
        for candidate in result.get_candidates()
    )


def test_protected_japanese_span_preserves_atoms_and_blocks_numeric_anchor():
    protected = "日本語 1234"
    text = f"{protected} / 12,50 кг"
    measurement_start = text.index("12,50")
    result = create_default_detector().detect(
        DetectionInput(
            text,
            language_spans=(
                LanguageSpan(0, len(protected), "ja"),
                LanguageSpan(measurement_start, len(text), "uk"),
            ),
            protected_ranges=((0, len(protected)),),
        )
    )

    assert result.status is ExecutionStatus.SUCCESS
    graph = result.graph
    assert graph.validate().valid
    blocked_atoms = [node for node in graph.nodes.values() if node.start < len(protected)]
    assert [graph.get_surface(node.id) for node in blocked_atoms] == ["日本語", "1234"]
    assert all(
        node.is_protected
        and not node.is_composable
        and not node.is_candidate
        and node.id not in result.anchor_ids
        for node in blocked_atoms
    )
    candidates = result.get_candidates()
    assert (candidates[0].text, candidates[0].start, candidates[0].end) == (
        "12,50 кг",
        measurement_start,
        len(text),
    )
    assert all(candidate.start >= len(protected) for candidate in candidates)


@pytest.mark.parametrize("text", ("", "\n\t  ", "тихий день"))
def test_empty_and_no_anchor_are_successful(text):
    result = create_default_detector().detect(DetectionInput(text))
    assert result.status is ExecutionStatus.SUCCESS
    assert result.diagnostics.termination_reason is TerminationReason.CONVERGENCE
    assert result.diagnostics.composition.agenda_steps == 0
    assert not result.anchor_ids
    assert result.get_candidates() == ()
    assert result.graph.is_sealed and result.graph.validate().valid
