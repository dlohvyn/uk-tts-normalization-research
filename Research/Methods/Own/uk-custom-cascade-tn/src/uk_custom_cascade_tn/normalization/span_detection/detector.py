"""Standalone detector facade and compact candidate projection."""

from contextlib import ExitStack, contextmanager
from dataclasses import replace
from time import perf_counter
from types import MappingProxyType

from ._immutable import freeze_attributes
from .atomic import BoundaryBuilder, DetectionInputValidator, UnicodeAtomicTokenizer
from .catalog import default_registries
from .contracts import (
    DetectionConfig,
    DetectionDiagnostics,
    DetectionInput,
    DetectionResult,
    DiagnosticError,
    DiagnosticsLevel,
    ExecutionStatus,
    FeatureContext,
    GraphInvariantError,
    RuleErrorPolicy,
    SpanCandidate,
    StaticContext,
    StructuralHypothesis,
    TerminationReason,
)
from .engine import (
    AnchorDetector,
    CompositionEngine,
    IndexedCompositionMatcher,
    default_agenda_factory,
)
from .graph import GraphBuilder
from .registry import DetectionConfigValidator, RuntimeBuilder

_DEFAULT_CONFIG = DetectionConfig()


class CandidateExtractor:
    def extract(self, graph):
        nodes = sorted(
            (node for node in graph.nodes.values() if node.is_candidate),
            key=lambda node: (node.start, -node.end),
        )
        return tuple(
            SpanCandidate(
                node.id,
                graph.get_surface(node.id),
                node.start,
                node.end,
                node.token_start,
                node.token_end,
                node.attributes,
                tuple(
                    StructuralHypothesis(
                        item.id,
                        item.rule_id,
                        item.attributes,
                        item.is_candidate,
                        item.is_composable,
                    )
                    for item in graph.get_derivations(node.id)
                ),
                node.anchor_matches,
            )
            for node in nodes
        )


def _enrich(tokens, input_data, runtime):
    context = FeatureContext(
        input_data.text,
        input_data.language,
        input_data.language_spans,
        runtime.config,
        runtime.resources,
    )
    enriched = []
    for token in tokens:
        attributes = dict(token.attributes)
        for provider in runtime.feature_providers:
            provided = freeze_attributes(provider.extractor.extract(token, context))
            unexpected = set(provided) - set(provider.feature_keys)
            collisions = attributes.keys() & provided.keys()
            if unexpected or collisions:
                raise ValueError(
                    f"Feature provider {provider.id!r}: undeclared keys {sorted(unexpected)}, "
                    f"colliding keys {sorted(collisions)}."
                )
            attributes.update(provided)
        enriched.append(replace(token, attributes=attributes))
    return tuple(enriched)


class SpanDetector:
    def __init__(
        self,
        *,
        tokenizer,
        graph_builder,
        anchor_detector,
        composition_engine,
        rule_registry,
        feature_registry,
        resource_registry,
        input_validator,
        config_validator,
        boundary_builder,
        runtime_builder,
        candidate_extractor,
    ):
        self.tokenizer = tokenizer
        self.graph_builder = graph_builder
        self.anchor_detector = anchor_detector
        self.composition_engine = composition_engine
        self.rule_registry = rule_registry
        self.feature_registry = feature_registry
        self.resource_registry = resource_registry
        self.input_validator = input_validator
        self.config_validator = config_validator
        self.boundary_builder = boundary_builder
        self.runtime_builder = runtime_builder
        self.candidate_extractor = candidate_extractor

    def detect(
        self, input_data: DetectionInput, config: DetectionConfig = _DEFAULT_CONFIG
    ) -> DetectionResult:
        with ExitStack() as run:
            return self._detect(input_data, config, run)

    def _detect(
        self, input_data: DetectionInput, config: DetectionConfig, run: ExitStack
    ) -> DetectionResult:
        timings = {}
        errors = []
        reasons = set()
        stage = "prepare"
        started = perf_counter()

        @contextmanager
        def measure(name):
            nonlocal stage
            stage = name
            begin = perf_counter()
            try:
                yield
            finally:
                timings[name] = (perf_counter() - begin) * 1000

        with measure("prepare"):
            input_data = self.input_validator.validate(input_data)
            config = self.config_validator.validate(config)
            runtime = self.runtime_builder.prepare(
                config,
                self.rule_registry,
                self.feature_registry,
                self.resource_registry,
            )
            config = runtime.config
            engine = self.composition_engine
            prepare_run = getattr(engine, "prepare_run", None)
            if prepare_run is not None:
                run.enter_context(prepare_run(runtime))

        graph = anchors = composition = None
        tokens = anchor_ids = candidates = ()
        try:
            with measure("boundaries"):
                boundaries = self.boundary_builder.build(input_data, config)
            with measure("tokenize"):
                tokens = tuple(self.tokenizer.tokenize(input_data.text, boundaries=boundaries))
            with measure("features"):
                tokens = _enrich(tokens, input_data, runtime)
            with measure("graph"):
                graph = self.graph_builder.build(input_data.text, tokens, boundaries=boundaries)
            static = StaticContext(
                input_data.text, tokens, input_data, config, boundaries, runtime.resources
            )
            with measure("anchors"):
                anchors = self.anchor_detector.detect(graph, runtime=runtime, static=static)
            anchor_ids = tuple(sorted((*anchors.primary_anchor_ids, *anchors.secondary_anchor_ids)))
            errors.extend(anchors.diagnostics.errors)
            if anchors.status is ExecutionStatus.FAILED:
                reasons.add(TerminationReason.INTERNAL_ERROR)
            else:
                if anchors.status is ExecutionStatus.PARTIAL:
                    reasons.add(TerminationReason.RULE_ERRORS_SKIPPED)
                with measure("composition"):
                    composition = engine.compose(graph, anchor_ids, runtime=runtime, static=static)
                details = composition.diagnostics
                errors.extend(details.errors)
                if details.termination_reason is not TerminationReason.CONVERGENCE:
                    reasons.add(details.termination_reason)
                if composition.status is ExecutionStatus.PARTIAL and details.errors:
                    reasons.add(TerminationReason.RULE_ERRORS_SKIPPED)
                if (
                    composition.status is ExecutionStatus.FAILED
                    and config.rule_error_policy is RuleErrorPolicy.SKIP_ATTEMPT
                    and any(stats.errors for stats in details.per_rule.values())
                ):
                    reasons.add(TerminationReason.RULE_ERRORS_SKIPPED)
            if TerminationReason.INTERNAL_ERROR not in reasons:
                if config.diagnostics_level is DiagnosticsLevel.DEBUG:
                    with measure("validate_graph"):
                        validation = graph.validate()
                        if not validation.valid:
                            raise GraphInvariantError(str(validation.issues))
                with measure("candidates"):
                    candidates = self.candidate_extractor.extract(graph)
        except Exception as error:  # noqa: BLE001 - phase failures produce FAILED.
            errors.append(DiagnosticError(stage, type(error).__name__, str(error)))
            reasons.add(TerminationReason.INTERNAL_ERROR)

        if TerminationReason.INTERNAL_ERROR in reasons:
            status = ExecutionStatus.FAILED
            candidates = ()
            if graph is not None:
                with measure("validate_failed_graph"):
                    try:
                        if not graph.validate().valid:
                            graph = None
                    except Exception as error:  # noqa: BLE001 - omit an unsafe graph.
                        errors.append(DiagnosticError(stage, type(error).__name__, str(error)))
                        graph = None
        elif reasons:
            status = ExecutionStatus.PARTIAL
        else:
            status = ExecutionStatus.SUCCESS
            reasons.add(TerminationReason.CONVERGENCE)
        if graph is not None:
            with measure("seal"):
                graph.seal()
        precedence = (
            TerminationReason.INTERNAL_ERROR,
            TerminationReason.MAX_AGENDA_STEPS,
            TerminationReason.RULE_ERRORS_SKIPPED,
            TerminationReason.CONVERGENCE,
        )
        ordered = tuple(reason for reason in precedence if reason in reasons)
        return DetectionResult(
            input_data.text,
            tokens,
            graph,
            anchor_ids,
            tuple(item.id for item in candidates),
            status,
            DetectionDiagnostics(
                len(input_data.text),
                len(tokens),
                len(anchor_ids),
                len(candidates),
                anchors.diagnostics if anchors else None,
                composition.diagnostics if composition else None,
                MappingProxyType(timings),
                (perf_counter() - started) * 1000,
                ordered[0],
                ordered,
                runtime.disabled_rules,
                tuple(errors),
            ),
            candidates,
        )


def create_default_detector():
    rules, features, resources = default_registries()
    return SpanDetector(
        tokenizer=UnicodeAtomicTokenizer(),
        graph_builder=GraphBuilder(),
        anchor_detector=AnchorDetector(),
        composition_engine=CompositionEngine(IndexedCompositionMatcher(), default_agenda_factory),
        rule_registry=rules,
        feature_registry=features,
        resource_registry=resources,
        input_validator=DetectionInputValidator(),
        config_validator=DetectionConfigValidator(),
        boundary_builder=BoundaryBuilder(),
        runtime_builder=RuntimeBuilder(),
        candidate_extractor=CandidateExtractor(),
    )
