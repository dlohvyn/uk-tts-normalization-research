from dataclasses import dataclass, replace
from functools import lru_cache

import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    AgendaStrategy,
    AnchorRule,
    AnchorType,
    CompositionEngine,
    CompositionRule,
    ConfigurationError,
    DetectionConfig,
    DetectionInput,
    DiagnosticsLevel,
    ExecutionError,
    ExecutionStatus,
    FeatureProvider,
    IndexedCompositionMatcher,
    NodeMatcher,
    NodeType,
    RuleErrorPolicy,
    TerminationReason,
    create_default_detector,
    default_agenda_factory,
)


@dataclass(frozen=True)
class Condition:
    function: object

    def evaluate(self, context):
        return self.function(context)


def matcher(*types, predicate=None):
    return NodeMatcher(frozenset(types), () if predicate is None else (Condition(predicate),))


DIGIT = matcher(NodeType.DIGIT)
WORD = matcher(NodeType.WORD)
SYMBOL = matcher(NodeType.SYMBOL)
SEQUENCE = matcher(NodeType.SEQUENCE)


def literal(text):
    return matcher(NodeType.SYMBOL, predicate=lambda context: context.surface() == text)


def form(expected):
    return matcher(
        NodeType.SEQUENCE,
        predicate=lambda context: context.operand.hypothesis.attributes.get("form") == expected,
    )


def custom_detector(*rules, anchor=DIGIT):
    detector = create_default_detector()
    detector.rule_registry.register_anchor_rule(
        AnchorRule("seed", anchor, AnchorType.PRIMARY, is_candidate=True)
    )
    for rule in rules:
        detector.rule_registry.register_composition_rule(rule)
    return detector


def custom_config(**options):
    return DetectionConfig(rule_sets=("custom",), feature_sets=(), **options)


def test_revision_requeues_and_enables_previously_unavailable_composition():
    detector = custom_detector(
        CompositionRule("early", 10, (DIGIT, literal(":"), DIGIT), attributes={"form": "early"}),
        CompositionRule(
            "suffix", 0, (literal(":"), DIGIT), attributes={"form": "suffix"}, is_candidate=False
        ),
        CompositionRule("late", 0, (DIGIT, form("suffix")), attributes={"form": "late"}),
        CompositionRule("consume_late", 0, (form("late"), literal("/"), WORD)),
        CompositionRule("consume_any", 0, (SEQUENCE, literal("/"), WORD)),
    )
    data = DetectionInput("1 : 2 / end")
    config = custom_config(diagnostics_level=DiagnosticsLevel.DEBUG)
    result = detector.detect(data, config)
    assert result.status is ExecutionStatus.SUCCESS
    graph = result.graph
    assert graph.validate().valid
    full = result.get_candidates()[0]
    assert full.text == data.text
    assert (full.start, full.end, full.token_start, full.token_end) == (0, 11, 0, 5)
    rules = [hypothesis.rule_id for hypothesis in full.hypotheses]
    assert rules.count("consume_any") == 2
    assert rules.count("consume_late") == 1
    provenance = {
        rule.rule_id: graph.get_derivation(rule.child_derivation_ids[0]).rule_id
        for rule in graph.get_derivations(full.id)
    }
    assert provenance["consume_late"] == "late"
    parent = graph.get_node(graph.nodes_by_interval[0, 5])
    assert parent.revision == 2
    assert parent.min_depth == 1

    log = result.diagnostics.composition
    trace = list(log.traces)
    rejected = next(
        i
        for i, event in enumerate(trace)
        if event.event == "operand_rejected"
        and event.rule_id == "consume_late"
        and event.node_ids == (parent.id,)
    )
    accepted = next(
        i
        for i, event in enumerate(trace)
        if event.event == "composition" and event.rule_id == "consume_late"
    )
    assert rejected < accepted
    assert log.duplicate_derivations > 0
    assert log.stale_agenda_items > 0
    repeated = detector.detect(data, config)
    assert repeated.get_candidates() == result.get_candidates()
    assert repeated.graph.derivations == graph.derivations
    assert repeated.diagnostics.composition.traces == log.traces
    assert repeated.diagnostics.composition.per_rule == log.per_rule

    shallow = detector.detect(data, replace(config, max_composition_depth=2))
    (outer,) = [candidate for candidate in shallow.get_candidates() if candidate.text == data.text]
    assert [item.rule_id for item in outer.hypotheses] == ["consume_any"]
    assert shallow.diagnostics.composition.rejected_by_depth_limit > 0

    stopped = detector.detect(data, replace(config, max_agenda_steps=log.agenda_steps - 1))
    assert stopped.status is ExecutionStatus.PARTIAL
    assert stopped.diagnostics.composition.agenda_steps == log.agenda_steps - 1
    assert stopped.diagnostics.composition.stale_agenda_items > 0


def test_unlimited_fifo_and_lifo_converge_to_exhaustive_trees():
    numeric = matcher(NodeType.DIGIT, NodeType.SEQUENCE)
    detector = custom_detector(CompositionRule("join", 0, (numeric, numeric)))

    @lru_cache
    def exhaustive(start, end):
        if end == start + 1:
            return (start,)
        return tuple(
            (left, right)
            for middle in range(start + 1, end)
            for left in exhaustive(start, middle)
            for right in exhaustive(middle, end)
        )

    def tree(graph, node_id, derivation_id):
        if derivation_id is None:
            return node_id
        derived = graph.get_derivation(derivation_id)
        return tuple(
            tree(graph, child, child_derivation)
            for child, child_derivation in zip(derived.child_ids, derived.child_derivation_ids)
        )

    for size in range(1, 6):
        text = " ".join(map(str, range(size)))
        for strategy in (AgendaStrategy.FIFO, AgendaStrategy.LIFO):
            result = detector.detect(DetectionInput(text), custom_config(agenda_strategy=strategy))
            assert result.status is ExecutionStatus.SUCCESS
            assert result.diagnostics.termination_reason is TerminationReason.CONVERGENCE
            graph = result.graph
            assert graph.validate().valid
            assert len(graph.nodes) == size * (size + 1) // 2
            for candidate in result.get_candidates():
                start, end = candidate.token_start, candidate.token_end
                actual = {
                    tree(graph, candidate.id, item.derivation_id) for item in candidate.hypotheses
                } or {start}
                assert actual == set(exhaustive(start, end))
                for child in graph.get_children(candidate.id):
                    assert child.token_end - child.token_start < end - start


def test_custom_agenda_factory_and_priority_of_rules():
    class Stack:
        def __init__(self):
            self.items = []

        def push(self, item):
            self.items.append(item)

        def pop(self):
            return self.items.pop()

        def __len__(self):
            return len(self.items)

    requested = []

    def factory(strategy):
        requested.append(strategy)
        return Stack()

    detector = custom_detector(
        CompositionRule("low", 0, (DIGIT, DIGIT)),
        CompositionRule("high_b", 10, (DIGIT, DIGIT)),
        CompositionRule("high_a", 10, (DIGIT, DIGIT)),
    )
    detector.composition_engine = CompositionEngine(IndexedCompositionMatcher(), factory)
    for run_count in (1, 2):
        result = detector.detect(
            DetectionInput("1 2"), custom_config(agenda_strategy=AgendaStrategy.PRIORITY)
        )
        assert result.status is ExecutionStatus.SUCCESS
        assert requested == [AgendaStrategy.PRIORITY] * run_count
        assert [item.rule_id for item in result.get_candidates()[0].hypotheses] == [
            "high_a",
            "high_b",
            "low",
        ]


@pytest.mark.parametrize("subclass", (False, True))
def test_detector_calls_replacement_engine_with_documented_signature(subclass):
    class DelegatingEngine:
        def __init__(self, delegate):
            self.delegate = delegate
            self.calls = 0

        def compose(self, graph, anchor_ids, *, runtime, static):
            self.calls += 1
            return self.delegate.compose(graph, anchor_ids, runtime=runtime, static=static)

    class EngineSubclass(CompositionEngine):
        calls = 0

        def compose(self, graph, anchor_ids, *, runtime, static):
            self.calls += 1
            return super().compose(graph, anchor_ids, runtime=runtime, static=static)

    detector = create_default_detector()
    engine = (
        EngineSubclass(IndexedCompositionMatcher(), default_agenda_factory)
        if subclass
        else DelegatingEngine(detector.composition_engine)
    )
    detector.composition_engine = engine

    result = detector.detect(DetectionInput("12,50"))

    assert engine.calls == 1
    assert result.status is ExecutionStatus.SUCCESS
    assert [item.text for item in result.get_candidates()] == ["12,50", "12", "50"]
    assert result.graph.is_sealed and result.graph.validate().valid


def test_invalid_custom_agenda_is_rejected_before_tokenization():
    class UnusedTokenizer:
        def tokenize(self, text, *, boundaries):
            pytest.fail("Tokenization started with an invalid agenda.")

    def invalid_factory(strategy):
        return []

    detector = create_default_detector()
    detector.tokenizer = UnusedTokenizer()
    detector.composition_engine = CompositionEngine(IndexedCompositionMatcher(), invalid_factory)

    with pytest.raises(ConfigurationError, match="Cannot prepare PRIORITY agenda"):
        detector.detect(
            DetectionInput("12,50"), DetectionConfig(agenda_strategy=AgendaStrategy.PRIORITY)
        )


def test_explicit_bounds_and_partial_budget():
    detector = create_default_detector()
    for config, rejected in (
        (DetectionConfig(max_span_tokens=2), "rejected_by_span_limit"),
        (DetectionConfig(max_composition_depth=0), "rejected_by_depth_limit"),
    ):
        result = detector.detect(DetectionInput("1,25 кг"), config)
        assert result.status is ExecutionStatus.SUCCESS
        assert getattr(result.diagnostics.composition, rejected) > 0
        assert "1,25 кг" not in {candidate.text for candidate in result.get_candidates()}
    exhausted = detector.detect(DetectionInput("1"), DetectionConfig(max_agenda_steps=1))
    assert exhausted.status is ExecutionStatus.SUCCESS
    stopped = detector.detect(DetectionInput("1,25"), DetectionConfig(max_agenda_steps=0))
    assert stopped.status is ExecutionStatus.PARTIAL
    assert stopped.diagnostics.termination_reason is TerminationReason.MAX_AGENDA_STEPS
    assert stopped.diagnostics.composition.agenda_steps == 0
    assert stopped.graph.is_sealed and stopped.graph.validate().valid
    assert [candidate.text for candidate in stopped.get_candidates()] == ["1", "25"]


def fail(_):
    raise RuntimeError("synthetic rule error")


@pytest.mark.parametrize("error_site", ("anchor", "matcher", "condition", "builder"))
@pytest.mark.parametrize("policy", (RuleErrorPolicy.FAIL_FAST, RuleErrorPolicy.SKIP_ATTEMPT))
def test_rule_error_policies_and_matcher_continuation(error_site, policy):
    class BadBuilder:
        def build(self, context):
            return {"collision": 2}

    word_or_symbol = matcher(NodeType.WORD, NodeType.SYMBOL)

    def reject_bad_operand(context):
        if context.surface() == "bad":
            return fail(context)
        return True

    bad = CompositionRule("bad", 10, (word_or_symbol, word_or_symbol))
    if error_site == "matcher":
        bad = replace(
            bad,
            pattern=(
                matcher(NodeType.WORD, NodeType.SYMBOL, predicate=reject_bad_operand),
                word_or_symbol,
            ),
        )
    elif error_site == "condition":
        bad = replace(bad, conditions=(Condition(fail),))
    elif error_site == "builder":
        bad = replace(bad, attributes={"collision": 1}, attribute_builder=BadBuilder())
    good = CompositionRule("good", 0, (literal("@"), WORD))
    detector = custom_detector(bad, good, anchor=literal("@"))
    if error_site == "anchor":
        detector.rule_registry.register_anchor_rule(
            AnchorRule(
                "bad_anchor",
                matcher(NodeType.WORD, predicate=fail),
                AnchorType.SECONDARY,
            )
        )
    result = detector.detect(
        DetectionInput("bad @ ok"),
        custom_config(
            rule_error_policy=policy,
            profile_rule_time=True,
            diagnostics_level=DiagnosticsLevel.DEBUG,
        ),
    )
    assert result.graph.is_sealed and result.graph.validate().valid
    assert result.diagnostics.errors
    if policy is RuleErrorPolicy.FAIL_FAST:
        assert result.status is ExecutionStatus.FAILED
        assert result.diagnostics.termination_reason is TerminationReason.INTERNAL_ERROR
        if error_site == "anchor":
            assert result.diagnostics.composition is None
            assert "composition" not in result.diagnostics.stage_timings_ms
        with pytest.raises(ExecutionError):
            result.get_candidates()
    else:
        assert result.status is ExecutionStatus.PARTIAL
        assert result.diagnostics.termination_reasons == (TerminationReason.RULE_ERRORS_SKIPPED,)
        candidate = next(item for item in result.get_candidates() if item.text == "@ ok")
        rules = {item.rule_id for item in candidate.hypotheses}
        assert "good" in rules
        if error_site == "matcher":
            assert "bad" in rules
        assert result.diagnostics.composition.per_rule["good"].elapsed_ms >= 0


def test_injected_matcher_uses_the_same_callback_error_policy():
    class DelegatingMatcher:
        def enumerate(self, active_node_id, rule, graph, static):
            yield from IndexedCompositionMatcher().enumerate(active_node_id, rule, graph, static)

    def reject_bad_operand(context):
        if context.surface() == "bad":
            return fail(context)
        return True

    word_or_symbol = matcher(NodeType.WORD, NodeType.SYMBOL)
    rule = CompositionRule(
        "test",
        0,
        (
            matcher(NodeType.WORD, NodeType.SYMBOL, predicate=reject_bad_operand),
            word_or_symbol,
        ),
    )
    detector = custom_detector(rule, anchor=literal("@"))
    detector.composition_engine = CompositionEngine(DelegatingMatcher(), default_agenda_factory)
    result = detector.detect(
        DetectionInput("bad @ ok"), custom_config(rule_error_policy=RuleErrorPolicy.SKIP_ATTEMPT)
    )
    assert result.status is ExecutionStatus.PARTIAL
    assert result.diagnostics.errors[0].rule_id == rule.id
    assert "@ ok" in {candidate.text for candidate in result.get_candidates()}


def test_budget_reason_precedes_skipped_anchor_errors():
    detector = custom_detector()
    detector.rule_registry.register_anchor_rule(
        AnchorRule(
            "bad_anchor",
            matcher(NodeType.DIGIT, predicate=fail),
            AnchorType.SECONDARY,
        )
    )
    result = detector.detect(
        DetectionInput("42"),
        custom_config(
            rule_error_policy=RuleErrorPolicy.SKIP_ATTEMPT,
            max_agenda_steps=0,
        ),
    )
    assert result.status is ExecutionStatus.PARTIAL
    assert result.diagnostics.termination_reasons == (
        TerminationReason.MAX_AGENDA_STEPS,
        TerminationReason.RULE_ERRORS_SKIPPED,
    )


def test_core_failures_are_not_skipped():
    class BrokenExtractor:
        def extract(self, token, context):
            return fail(context)

    class BrokenMatcher:
        def enumerate(self, active_node_id, rule, graph, static):
            yield from ()
            fail(static)

    detector = create_default_detector()
    detector.feature_registry.register(
        FeatureProvider("broken", "broken", ("broken.key",), BrokenExtractor())
    )
    config = DetectionConfig(
        feature_sets=("broken", "structural", "uk"), rule_error_policy=RuleErrorPolicy.SKIP_ATTEMPT
    )
    result = detector.detect(DetectionInput("1,2"), config)
    assert result.status is ExecutionStatus.FAILED and result.graph is None
    assert result.diagnostics.errors[0].stage == "features"
    assert result.diagnostics.anchor_detection is None
    assert result.diagnostics.composition is None

    detector.composition_engine = CompositionEngine(BrokenMatcher(), default_agenda_factory)
    result = detector.detect(
        DetectionInput("1,2"), DetectionConfig(rule_error_policy=RuleErrorPolicy.SKIP_ATTEMPT)
    )
    assert result.status is ExecutionStatus.FAILED
    assert result.graph.is_sealed
    assert result.diagnostics.composition.termination_reason is TerminationReason.INTERNAL_ERROR


def test_anchor_rules_share_initial_snapshot_and_primary_takes_precedence():
    detector = custom_detector()
    detector.rule_registry.register_anchor_rule(
        AnchorRule(
            "secondary",
            matcher(
                NodeType.DIGIT,
                predicate=lambda context: (
                    context.operand.anchor_type is None and not context.operand.anchor_matches
                ),
            ),
            AnchorType.SECONDARY,
        )
    )
    result = detector.detect(DetectionInput("1"), custom_config())
    (candidate,) = result.get_candidates()
    assert not candidate.hypotheses
    assert [match.rule_id for match in candidate.anchor_matches] == ["secondary", "seed"]
    assert result.graph.get_node(0).anchor_type is AnchorType.PRIMARY
