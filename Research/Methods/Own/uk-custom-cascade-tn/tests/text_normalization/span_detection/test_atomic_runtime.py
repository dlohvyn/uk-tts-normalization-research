from dataclasses import replace
from random import Random

import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    AgendaStrategy,
    AnchorRule,
    AnchorType,
    CompositionRule,
    ConfigurationError,
    DependencyPolicy,
    DetectionConfig,
    DetectionInput,
    DetectionInputValidator,
    ExecutionStatus,
    FeatureProvider,
    InputValidationError,
    LanguageSpan,
    NodeMatcher,
    NodeType,
    RuleDependencies,
    create_default_detector,
)


def test_unicode_tokens_features_and_exact_source():
    source = "ё\u0301 пʼять １２٣ ½ ² ₄ XXI ⅻ AБ 💬 \u0301 'кіт'\x1c42"
    result = create_default_detector().detect(DetectionInput(source))
    assert result.status is ExecutionStatus.SUCCESS
    assert result.source_text == source
    surfaces = [source[token.start : token.end] for token in result.tokens]
    assert surfaces == [
        "ё\u0301",
        "пʼять",
        "１２٣",
        "½",
        "²",
        "₄",
        "XXI",
        "ⅻ",
        "AБ",
        "💬",
        "\u0301",
        "'",
        "кіт",
        "'",
        "42",
    ]
    by_surface = dict(zip(surfaces, result.tokens))
    assert by_surface["пʼять"].type is NodeType.WORD
    assert by_surface["пʼять"].attributes["uk.has_vowels"]
    assert "uk.has_vowels" not in by_surface["ё\u0301"].attributes
    assert by_surface["１２٣"].type is NodeType.DIGIT
    assert by_surface["１２٣"].attributes["ascii_digits"] == "123"
    assert not by_surface["１２٣"].attributes["fullwidth_digits"]
    assert by_surface["½"].type is NodeType.SYMBOL
    assert by_surface["½"].attributes["fraction"] == {"numerator": 1, "denominator": 2}
    assert by_surface["²"].attributes["superscript"]
    assert by_surface["²"].attributes["digit_value"] == 2
    assert by_surface["₄"].attributes["subscript"]
    assert by_surface["₄"].attributes["digit_value"] == 4
    assert by_surface["XXI"].type is NodeType.WORD
    assert by_surface["XXI"].attributes["roman_value"] == 21
    assert by_surface["ⅻ"].type is NodeType.SYMBOL
    assert by_surface["ⅻ"].attributes["roman_value"] == 12
    assert by_surface["AБ"].attributes["script"] == "Zzzz"
    assert by_surface["\u0301"].type is NodeType.SYMBOL
    assert all(token.index == i for i, token in enumerate(result.tokens))


def test_randomized_source_intervals_and_graph_invariants():
    rng = Random(19241)
    detector = create_default_detector()
    alphabet = "АбʼA日\u0301½²1２٣,.@–\n\r \t\u00a0💬"
    config = DetectionConfig(hard_boundary_chars=("\r", "\n", "@"))

    for _ in range(96):
        text = "".join(rng.choices(alphabet, k=rng.randrange(25)))
        offsets = range(len(text) + 1)
        hard = tuple(rng.choices(offsets, k=rng.randrange(5)))
        protected = ()
        if text:
            protected = tuple(
                tuple(sorted(rng.sample(offsets, 2))) for _ in range(rng.randrange(5))
            )
        data = DetectionInput(text, hard_boundaries=hard, protected_ranges=protected)
        result = detector.detect(data, config)
        assert result.status is ExecutionStatus.SUCCESS, data
        assert result.source_text == text
        graph = result.graph
        validation = graph.validate()
        assert graph.is_sealed and validation.valid, (data, validation.issues)

        covered = [False] * len(text)
        for index, token in enumerate(result.tokens):
            assert token.index == index
            assert 0 <= token.start < token.end <= len(text), data
            for offset in range(token.start, token.end):
                assert not covered[offset], data
                covered[offset] = True
        assert covered == [not char.isspace() for char in text], data

        for node in graph.nodes.values():
            assert (node.start, node.end) == (
                result.tokens[node.token_start].start,
                result.tokens[node.token_end - 1].end,
            )
            assert all(not node.start < boundary < node.end for boundary in hard), data
            assert graph.nodes_by_interval[node.start, node.end] == node.id
            if node.is_candidate or node.is_composable:
                assert not any(node.start < end and start < node.end for start, end in protected), (
                    data
                )
                assert not set(text[node.start : node.end]).intersection(
                    config.hard_boundary_chars
                ), data
        for item in result.get_candidates():
            assert item.text == text[item.start : item.end], data


def test_normalize_ranges_and_keep_language_boundaries_soft():
    data = DetectionInput(
        "12,50 кг 99",
        language_spans=(
            LanguageSpan(6, 8, "uk"),
            LanguageSpan(0, 3, "zxx"),
            LanguageSpan(3, 5, "zxx"),
        ),
        protected_ranges=((10, 11), (9, 10)),
        hard_boundaries=(11, 0, 11),
    )
    validated = DetectionInputValidator().validate(data)
    assert validated.protected_ranges == ((9, 11),)
    assert validated.hard_boundaries == (0, 11)
    assert validated.language_spans == (LanguageSpan(0, 5, "zxx"), LanguageSpan(6, 8, "uk"))
    result = create_default_detector().detect(data)
    assert "12,50 кг" in {candidate.text for candidate in result.get_candidates()}
    protected = next(node for node in result.graph.nodes.values() if node.start == 9)
    assert protected.is_protected and not protected.is_composable and not protected.anchor_matches


@pytest.mark.parametrize(
    "data",
    (
        DetectionInput(None),
        DetectionInput("abc", hard_boundaries=(True,)),
        DetectionInput("abc", hard_boundaries=(4,)),
        DetectionInput("abc", protected_ranges=((2, 2),)),
        DetectionInput("abc", language_spans=(LanguageSpan(0, 2, "uk"), LanguageSpan(1, 3, "en"))),
        DetectionInput("abc", language=""),
    ),
)
def test_invalid_input_raises_before_execution(data):
    with pytest.raises(InputValidationError):
        create_default_detector().detect(data)


def test_boundaries_split_runs_and_block_symbols_and_gaps():
    detector = create_default_detector()
    result = detector.detect(
        DetectionInput(
            "123456 abcdef 10–15 1 250\n3 450",
            hard_boundaries=(3, 10),
            protected_ranges=((21, 22),),
        ),
        DetectionConfig(hard_boundary_chars=("–", "\n")),
    )
    assert [result.graph.get_surface(token.index) for token in result.tokens][:4] == [
        "123",
        "456",
        "abc",
        "def",
    ]
    blocked = next(
        node for node in result.graph.nodes.values() if result.graph.get_surface(node.id) == "–"
    )
    assert not blocked.is_protected and not blocked.is_composable and blocked.anchor_type is None
    texts = {candidate.text for candidate in result.get_candidates()}
    assert "123456" not in texts
    assert "10–15" not in texts
    assert "1 250" not in texts
    assert "3 450" in texts
    assert result.graph.validate().valid


@pytest.mark.parametrize(
    "config",
    (
        DetectionConfig(rule_sets=("unknown",)),
        DetectionConfig(feature_sets=("unknown",)),
        DetectionConfig(enabled_rule_ids=("unknown",)),
        DetectionConfig(disabled_rule_ids=("unknown",)),
        DetectionConfig(max_span_tokens=0),
        DetectionConfig(max_agenda_steps=True),
        DetectionConfig(max_composition_depth=-1),
        DetectionConfig(hard_boundary_chars=("\r\n",)),
        DetectionConfig(agenda_strategy=AgendaStrategy.PRIORITY),
    ),
)
def test_invalid_config_raises_before_execution(config):
    with pytest.raises(ConfigurationError):
        create_default_detector().detect(DetectionInput("42"), config)


def test_rule_dependencies_whitelist_and_disabled_precedence():
    detector = create_default_detector()
    rule = AnchorRule(
        "custom.required",
        NodeMatcher(frozenset({NodeType.WORD})),
        AnchorType.PRIMARY,
        dependencies=RuleDependencies(("custom.absent",), ("custom.missing",)),
    )
    detector.rule_registry.register_anchor_rule(rule)
    config = DetectionConfig(rule_sets=("custom",))
    with pytest.raises(ConfigurationError, match="custom.absent"):
        detector.detect(DetectionInput("слово"), config)
    result = detector.detect(
        DetectionInput("слово"), replace(config, dependency_policy=DependencyPolicy.SKIP_RULE)
    )
    assert result.status is ExecutionStatus.SUCCESS
    (disabled,) = result.diagnostics.disabled_rules
    assert disabled.missing_features == ("custom.absent",)
    assert disabled.missing_resources == ("custom.missing",)
    result = detector.detect(
        DetectionInput("42"),
        DetectionConfig(
            enabled_rule_ids=("common.digit_anchor",),
            disabled_rule_ids=("common.digit_anchor",),
        ),
    )
    assert not result.anchor_ids and not result.get_candidates()
    assert not detector.detect(
        DetectionInput("42"), DetectionConfig(enabled_rule_ids=())
    ).anchor_ids


def test_rule_override_has_global_ids_and_preserves_type():
    detector = create_default_detector()
    registry = detector.rule_registry
    original = next(
        rule for rule in registry.get_anchor_rules() if rule.id == "common.digit_anchor"
    )
    with pytest.raises(ConfigurationError, match="Duplicate"):
        registry.register_anchor_rule(original)
    matcher = original.matcher
    with pytest.raises(ConfigurationError, match="type"):
        registry.register_composition_rule(
            CompositionRule(original.id, 0, (matcher, matcher)), override=True
        )
    registry.register_anchor_rule(
        replace(original, is_candidate=False), rule_set="common", override=True
    )
    result = detector.detect(DetectionInput("42"))
    assert result.anchor_ids == (0,) and not result.get_candidates()


class Extractor:
    def extract(self, token, context):
        return {"custom.x": context.resources.get("custom.resource")}


def test_feature_resources_and_ownership():
    detector = create_default_detector()
    feature = FeatureProvider(
        "custom.first", "custom", ("custom.x",), Extractor(), ("custom.resource",)
    )
    detector.feature_registry.register(feature)
    config = DetectionConfig(
        feature_sets=("custom",), rule_sets=(), dependency_policy=DependencyPolicy.SKIP_RULE
    )
    with pytest.raises(ConfigurationError, match="lacks resources"):
        detector.detect(DetectionInput("42"), config)
    values = {"items": [1]}
    detector.resource_registry.register("custom.resource", values)
    snapshot = detector.resource_registry.snapshot()
    values["items"].append(2)
    detector.resource_registry.register("custom.resource", {"items": [3]}, override=True)
    assert snapshot.get("custom.resource")["items"] == (1,)
    result = detector.detect(DetectionInput("42"), config)
    data = result.tokens[0].attributes["custom.x"]
    assert data["items"] == (3,)
    with pytest.raises(TypeError):
        data["items"] = ()
    detector.feature_registry.register(replace(feature, id="custom.second"))
    with pytest.raises(ConfigurationError, match="Conflicting feature keys"):
        detector.detect(DetectionInput("42"), config)


def test_en_feature_and_rule_presets_are_opt_in():
    detector = create_default_detector()
    result = detector.detect(
        DetectionInput("42 kg", language="uk"),
        DetectionConfig(rule_sets=("common", "en"), feature_sets=("structural", "en")),
    )
    assert result.tokens[-1].attributes["en.consonant_only"]
    assert [c.text for c in result.get_candidates()] == ["42 kg", "42"]
