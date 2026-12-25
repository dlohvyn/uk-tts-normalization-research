import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    DetectionInput,
    ExecutionStatus,
    create_default_detector,
)


@pytest.fixture(scope="module")
def detector():
    return create_default_detector()


def _detect(detector, source):
    result = detector.detect(DetectionInput(source))
    assert result.status is ExecutionStatus.SUCCESS
    assert result.source_text == source
    assert result.graph.validate().valid
    return result


def _candidate(result, surface, form):
    return next(
        candidate
        for candidate in result.get_candidates()
        if candidate.text == surface
        and any(item.attributes.get("form") == form for item in candidate.hypotheses)
    )


@pytest.mark.parametrize(
    ("body", "form"),
    (
        ("вул. Зелена", "address_street"),
        ("вул. Зелена, буд. 12", "address"),
        ("вул. Шевченка, 15-А", "address"),
        ("просп. Свободи, буд. 10/2", "address"),
        ("с. Нова Каховка", "address_locality"),
        ("м. Київ, вул. Зелена, буд. 12, кв. 42", "address"),
        ("м. Київ, індекс 01001", "address"),
        ("кв. 42", "address_unit"),
        ("оф. 05", "address_unit"),
        ("оф. AB-12", "address_unit"),
        ("індекс 01001", "address_postal"),
        ("поштовий індекс 01001", "address_postal"),
    ),
)
def test_address_forms_preserve_exact_source_boundaries(detector, body, form):
    prefix = "Дані: «"
    source = f"{prefix}{body}»; далі."
    result = _detect(detector, source)

    candidate = _candidate(result, body, form)

    assert (candidate.start, candidate.end) == (len(prefix), len(prefix) + len(body))


def test_unlisted_proper_name_composes_without_a_street_name_dictionary(detector):
    body = "пров. Незнайомих Вулиць"
    result = _detect(detector, body)

    assert _candidate(result, body, "address_street")


def test_composite_address_keeps_nested_components_and_rule_provenance(detector):
    body = "вул. Зелена, буд. 12, кв. 42"
    result = _detect(detector, f"Адреса: {body}; магазин поруч.")
    address = _candidate(result, body, "address")
    derivation = next(
        item
        for item in result.graph.get_derivations(address.id)
        if item.rule_id == "uk.address_extend_unit"
    )
    children = result.graph.get_children(address.id, derivation_id=derivation.id)

    assert [result.graph.get_surface(item.id) for item in children] == [
        "вул. Зелена, буд. 12",
        ",",
        "кв. 42",
    ]
    previous_address = children[0]
    assert any(
        item.attributes.get("form") == "address"
        for item in result.graph.get_derivations(previous_address.id)
    )
    assert any(
        item.rule_id == "uk.address_unit_dotted"
        for item in result.graph.get_derivations(children[2].id)
    )


def test_house_suffix_keeps_numeric_and_address_number_interpretations(detector):
    result = _detect(detector, "вул. Шевченка, 15-А")

    _candidate(result, "вул. Шевченка, 15-А", "address")
    number = _candidate(result, "15-А", "address_number")
    forms = {item.attributes.get("form") for item in number.hypotheses}
    assert {"address_number", "ordinal_suffix"} <= forms


def test_office_identifier_reuses_the_existing_identifier_hypothesis(detector):
    result = _detect(detector, "оф. AB-12")
    office = _candidate(result, "оф. AB-12", "address_unit")
    derivation = next(
        item
        for item in result.graph.get_derivations(office.id)
        if item.rule_id == "uk.address_unit_dotted"
    )
    value = result.graph.get_children(office.id, derivation_id=derivation.id)[1]

    assert any(
        item.attributes.get("form") == "identifier"
        for item in result.graph.get_derivations(value.id)
    )


@pytest.mark.parametrize(
    "source",
    (
        "вул.",
        "вулиця життя прекрасне",
        "Зелена, буд. 12",
        "вул. Зелена, магазин поруч",
        "вул. Зелена\nбуд. 12",
        "вул. Зелена. Магазин 12",
        "поштовий індекс 0100",
        "буд. 1234567",
    ),
)
def test_incomplete_prose_and_unbounded_fragments_do_not_compose(detector, source):
    result = _detect(detector, source)
    full_surface_forms = {
        item.attributes.get("form")
        for candidate in result.get_candidates()
        if candidate.text == source
        for item in candidate.hypotheses
    }

    assert not full_surface_forms & {"address", "address_street", "address_locality"}


def test_neighboring_numbers_do_not_cross_building_number_structure(detector):
    result = _detect(detector, "вул. Зелена, буд. 10/2")

    assert _candidate(result, "вул. Зелена, буд. 10/2", "address")
    assert not any(
        candidate.text == "вул. Зелена, буд. 10"
        and any(item.attributes.get("form") == "address" for item in candidate.hypotheses)
        for candidate in result.get_candidates()
    )
    assert not any(
        candidate.text == "буд. 10"
        and any(item.attributes.get("form") == "address_building" for item in candidate.hypotheses)
        for candidate in result.get_candidates()
    )
