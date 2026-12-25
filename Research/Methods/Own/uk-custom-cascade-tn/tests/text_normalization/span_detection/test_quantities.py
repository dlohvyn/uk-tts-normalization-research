import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    DetectionConfig,
    DetectionInput,
    ExecutionStatus,
    create_default_detector,
)


@pytest.fixture(scope="module")
def detector():
    return create_default_detector()


def _detect(detector, source, config=None, **kwargs):
    detection_config = config or DetectionConfig()
    result = detector.detect(DetectionInput(source, **kwargs), detection_config)
    assert result.status is ExecutionStatus.SUCCESS
    assert result.source_text == source
    assert result.graph.validate().valid
    return result


def _forms(candidate):
    return {item.attributes["form"] for item in candidate.hypotheses if item.is_candidate}


def _exact(result, source, form):
    candidate = next(candidate for candidate in result.get_candidates() if candidate.text == source)
    assert form in _forms(candidate)
    return candidate


@pytest.mark.parametrize(
    ("source", "form"),
    (
        ("2,4 млрд", "magnitude"),
        ("3 мільйони", "magnitude"),
        ("2 млн грн", "money"),
        ("2,4 млрд грн", "money"),
        ("2 тис.", "magnitude"),
        ("$250", "money"),
        ("€100", "money"),
        ("100 €", "money"),
        ("250 USD", "money"),
        ("USD 250", "money"),
        ("−$250", "money"),
        ("250 гривнями", "money"),
        ("25 кг", "quantity"),
        ("25 кілограмами", "quantity"),
        ("12,5 міліметрів", "quantity"),
        ("90 км/год", "unit_rate"),
        ("2 кг·м", "unit_compound"),
        ("20 × 30 см", "dimension"),
        ("10–15 кг", "quantity_range"),
        ("€10–15", "quantity_range"),
        ("10–15 €", "quantity_range"),
        ("USD 10–15", "quantity_range"),
        ("10–15 USD", "quantity_range"),
        ("10–15%", "quantity_range"),
        ("25°C", "temperature"),
        ("25 °C", "temperature"),
        ("−5 °F", "temperature"),
        ("10–15 °C", "temperature"),
        ("25℃", "temperature"),
        ("12%", "quantity"),
        ("1 250 кг", "quantity"),
        ("01 234 кг", "quantity"),
        ("1,250 кг", "quantity"),
    ),
)
def test_quantity_families_preserve_exact_source_spans(detector, source, form):
    result = _detect(detector, f"До {source}, потім.")
    prefix = "До "
    candidate = _exact(result, source, form)
    assert (candidate.start, candidate.end) == (len(prefix), len(prefix) + len(source))


@pytest.mark.parametrize(
    "source",
    (
        "$",
        "USD",
        "25°",
        "25 °",
        "250 usd",
        "250 XYZ",
        "USD250",
        "250USD",
        "10 20 кг",
        "2 кг//год",
        "20 × 30",
        "20 + 30 см",
        "2 + 3 кг",
        "2 млн грн/год",
        "2 год 15 хв кг",
        "10–15 мільйони",
        "25 °Q",
        "2 млн млрд грн",
    ),
)
def test_quantity_rules_reject_unjustified_or_incomplete_compositions(detector, source):
    result = _detect(detector, source)
    start_forms = {
        "magnitude",
        "quantity",
        "money",
        "measurement",
        "quantity_range",
        "temperature",
        "unit_rate",
        "unit_compound",
        "dimension",
    }
    assert not any(
        candidate.text == source and _forms(candidate) & start_forms
        for candidate in result.get_candidates()
    )


def test_magnitude_scale_and_currency_keep_selected_derivation_provenance(detector):
    source = "2 млн грн"
    result = _detect(detector, source)
    magnitude = next(
        candidate
        for candidate in result.get_candidates()
        if candidate.text == "2 млн" and "magnitude" in _forms(candidate)
    )
    magnitude_derivation = next(
        item
        for item in result.graph.get_derivations(magnitude.id)
        if item.attributes["form"] == "magnitude"
    )
    assert magnitude_derivation.attributes["scale"] == 1_000_000

    money = _exact(result, source, "money")
    money_derivation = next(
        item
        for item in result.graph.get_derivations(money.id)
        if item.rule_id == "uk.quantity_currency_word"
    )
    assert result.graph.get_derivation(money_derivation.child_derivation_ids[0]).rule_id == (
        "uk.quantity_magnitude"
    )


def test_quantity_attachment_keeps_ambiguous_grouped_decimal_derivations(detector):
    source = "1,250 кг"
    result = _detect(detector, source)
    quantity = _exact(result, source, "quantity")
    numeric_child_forms = {
        result.graph.get_derivation(child_id).attributes["form"]
        for derivation in result.graph.get_derivations(quantity.id)
        if derivation.rule_id == "uk.quantity_unit"
        for child_id in derivation.child_derivation_ids
        if child_id is not None
    }

    assert numeric_child_forms == {"decimal", "grouped"}


def test_dimensions_keep_arithmetic_alternative_without_accepting_general_expressions(detector):
    source = "20 × 30 см"
    result = _detect(detector, source)
    dimension = _exact(result, source, "dimension")
    derivation = next(
        item
        for item in result.graph.get_derivations(dimension.id)
        if item.rule_id == "uk.quantity_dimension"
    )
    children = result.graph.get_children(dimension.id, derivation_id=derivation.id)
    assert [result.graph.get_surface(node.id) for node in children] == [
        "20",
        "×",
        "30",
        "см",
    ]
    assert any(
        candidate.text == "20 × 30"
        and any("math_expression" == item.attributes["form"] for item in candidate.hypotheses)
        for candidate in result.get_candidates()
    )
    arithmetic = _detect(detector, "2 + 3 кг")
    assert not any(
        candidate.text == "2 + 3 кг" and "dimension" in _forms(candidate)
        for candidate in arithmetic.get_candidates()
    )


def test_shared_unit_range_preserves_existing_measurement_and_numeric_range(detector):
    result = _detect(detector, "10–15 кг")
    candidate = _exact(result, "10–15 кг", "quantity_range")
    assert "measurement" in _forms(candidate)
    derivations = result.graph.get_derivations(candidate.id)
    assert {item.rule_id for item in derivations} >= {"uk.quantity_range_unit", "uk.measurement"}


def test_duration_arithmetic_and_quantity_hypotheses_remain_separate(detector):
    result = _detect(detector, "2 + 3 кг; 2 год 15 хв")
    by_text = {candidate.text: candidate for candidate in result.get_candidates()}
    assert "math_expression" in _forms(by_text["2 + 3"])
    assert "quantity" in _forms(by_text["3 кг"])
    assert "duration" in _forms(by_text["2 год 15 хв"])
    assert not any(
        candidate.text == "2 + 3 кг" and "quantity" in _forms(candidate)
        for candidate in result.get_candidates()
    )
    assert not any(
        candidate.text == "2 год 15 хв" and "unit_rate" in _forms(candidate)
        for candidate in result.get_candidates()
    )


def test_english_magnitudes_and_units_are_opt_in(detector):
    source = "2 million dollars"
    default = _detect(detector, source)
    assert not any(
        candidate.text == source and "money" in _forms(candidate)
        for candidate in default.get_candidates()
    )
    english = DetectionConfig(rule_sets=("common", "en", "uk"))
    result = _detect(detector, source, english)
    _exact(result, source, "money")
    assert _exact(result, "2 million", "magnitude").hypotheses


def test_english_magnitude_rule_does_not_absorb_sentence_final_period(detector):
    english = DetectionConfig(rule_sets=("common", "en", "uk"))
    result = _detect(detector, "2 million.", english)
    _exact(result, "2 million", "magnitude")
    assert not any(
        candidate.text == "2 million." and "magnitude" in _forms(candidate)
        for candidate in result.get_candidates()
    )
