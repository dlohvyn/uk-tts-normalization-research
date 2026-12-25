from dataclasses import dataclass

import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    BUILTIN_STRUCTURAL_FORM_SPECS,
    CompositionRule,
    DetectionInput,
    NodeMatcher,
    NodeType,
    StructuralFormId,
    StructuralFormRegistry,
    StructuralFormSpec,
    builtin_structural_form_registry,
    create_default_detector,
)
from uk_custom_cascade_tn.normalization.span_detection.catalog import default_registries


@dataclass(frozen=True)
class _Condition:
    def evaluate(self, context):
        return True


def _rule_form_references(rule):
    conditions = list(rule.conditions)
    conditions.extend(condition for matcher in rule.pattern for condition in matcher.conditions)
    for condition in conditions:
        yield from getattr(getattr(condition, "predicate", None), "form_ids", ())


def test_builtin_form_ids_are_stable_and_registry_is_complete():
    registry = builtin_structural_form_registry()

    assert len(BUILTIN_STRUCTURAL_FORM_SPECS) == len(StructuralFormId)
    assert set(registry.snapshot()) == {form.value for form in StructuralFormId}
    for spec in registry.snapshot().values():
        assert spec.id
        assert spec.description
        assert "form" in spec.required_attributes
        assert spec.required_attributes.isdisjoint(spec.optional_attributes)
        assert spec.operand_relationships


def test_builtin_producers_and_consumers_resolve_to_registered_forms():
    registry = builtin_structural_form_registry()
    rules, _, _ = default_registries()
    producers = {}
    consumers = {}

    for rule in rules.get_composition_rules():
        form = rule.attributes.get("form")
        assert registry.contains(form), f"unregistered output form {form!r} from {rule.id}"
        producers.setdefault(form, []).append(rule)
        for form_id in _rule_form_references(rule):
            assert registry.contains(form_id), (
                f"unregistered consumed form {form_id!r} in {rule.id}"
            )
            consumers.setdefault(form_id, set()).add(rule.id)

    assert set(producers) == set(registry.snapshot())
    for form_id, spec in registry.snapshot().items():
        form_producers = producers[form_id]
        assert spec.produced_as_candidate is any(rule.is_candidate for rule in form_producers)
        assert spec.produced_as_intermediate is any(
            not rule.is_candidate and rule.is_composable for rule in form_producers
        )

    expected_relationships = {
        StructuralFormId.IDENTIFIER_FRAGMENT.value: {
            "common.compact_identifier_suffix",
            "common.connected_identifier_suffix",
            "common.identifier_fragment_extend",
        },
        StructuralFormId.SLASH_PAIR.value: {
            "common.date_delimited",
            "common.numeric_field_sequence",
        },
        StructuralFormId.DOT_PAIR.value: {"common.numeric_field_sequence"},
        StructuralFormId.GROUPED.value: {
            "common.group_extend",
            "common.group_punctuated_extend",
            "common.grouped_decimal",
            "common.range",
        },
        StructuralFormId.COLON_FIELDS.value: {
            "common.colon_range",
            "common.math_binary",
            "common.math_extend",
        },
        StructuralFormId.EMAIL_CORE.value: {
            "common.email_domain_label",
            "common.email_local_prefix_core",
        },
        StructuralFormId.DOTTED_INITIAL.value: {
            "common.initials_join",
            "common.initials_prefix",
        },
        StructuralFormId.SLASH_FRACTION.value: {
            "common.mixed_slash_fraction",
            "common.math_binary",
        },
        StructuralFormId.LEADING_ZERO_SEQUENCE.value: {
            "common.leading_zero_extend",
            "common.range",
        },
        StructuralFormId.SUBSCRIPT_NUMBER.value: {
            "common.subscript_number",
            "common.unicode_script_fraction",
        },
        StructuralFormId.SUPERSCRIPT_NUMBER.value: {
            "common.superscript_number",
            "common.unicode_script_fraction",
            "common.math_superscript",
        },
        StructuralFormId.VERSION_PREFIX.value: {"common.version_field"},
    }
    for form_id, expected in expected_relationships.items():
        assert expected <= consumers[form_id]


def test_rule_outputs_satisfy_declared_structural_attributes():
    forms = builtin_structural_form_registry()
    detector = create_default_detector()
    for text in (
        "12.05.2026",
        "2026/12/09",
        "H2O",
        "2 год 15 хв",
        "Введіть «?!».",
        "О. М. Коваль",
        "1,250,000",
        "12.345,06",
        "00 42",
        "¹²⁄₃₄",
    ):
        result = detector.detect(DetectionInput(text))
        assert result.graph is not None
        for derivation in result.graph.derivations.values():
            form = derivation.attributes.get("form")
            assert form is not None
            spec = forms.get(form)
            assert spec.required_attributes <= derivation.attributes.keys()
            assert derivation.attributes.keys() <= (
                spec.required_attributes | spec.optional_attributes
            )


def test_custom_structural_forms_remain_registerable_and_usable_by_rules():
    custom = StructuralFormSpec(
        "custom.expression",
        "A project-specific expression structure.",
        operand_relationships=("custom operand + delimiter + custom operand",),
    )
    forms = builtin_structural_form_registry()
    forms.register(custom)

    assert isinstance(forms, StructuralFormRegistry)
    assert forms.get("custom.expression") is custom
    assert not builtin_structural_form_registry().contains("custom.expression")
    with pytest.raises(ValueError, match="Duplicate structural form ID"):
        forms.register(custom)

    registered = CompositionRule(
        "custom.expression_rule",
        0,
        (
            NodeMatcher(frozenset({NodeType.DIGIT})),
            NodeMatcher(frozenset({NodeType.SYMBOL})),
            NodeMatcher(frozenset({NodeType.DIGIT})),
        ),
        (_Condition(),),
        {"form": custom.id},
    )
    detector = create_default_detector()
    detector.rule_registry.register_composition_rule(registered, rule_set="common")
    result = detector.detect(DetectionInput("1+2"))
    candidate = next(item for item in result.get_candidates() if item.text == "1+2")
    assert any(
        hypothesis.rule_id == "custom.expression_rule"
        and hypothesis.attributes["form"] == "custom.expression"
        for hypothesis in candidate.hypotheses
    )
