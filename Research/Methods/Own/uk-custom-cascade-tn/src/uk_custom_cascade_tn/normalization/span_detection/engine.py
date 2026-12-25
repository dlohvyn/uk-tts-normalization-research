"""Anchor detection and iterative, indexed composition."""

from collections import Counter, defaultdict, deque
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from time import perf_counter
from types import MappingProxyType

from ._immutable import canonical_json, freeze_attributes
from .contracts import (
    Agenda,
    AgendaItem,
    AgendaStrategy,
    AnchorDetectionResult,
    AnchorDiagnostics,
    AnchorMatch,
    AnchorType,
    CompositionAttempt,
    CompositionContext,
    CompositionDiagnostics,
    CompositionExecutionResult,
    CompositionMatch,
    CompositionResult,
    ConfigurationError,
    DetectionRuntime,
    DiagnosticError,
    DiagnosticsLevel,
    ExecutionStatus,
    NodeContext,
    NodeType,
    RuleErrorPolicy,
    RuleExecutionError,
    RuleStatistics,
    TerminationReason,
    TraceEvent,
)
from .graph import operand_view


def default_agenda_factory(strategy):
    if strategy is AgendaStrategy.FIFO:
        return _DequeAgenda(lifo=False)
    if strategy is AgendaStrategy.LIFO:
        return _DequeAgenda(lifo=True)
    raise ConfigurationError(f"No agenda implementation for {strategy!r}.")


class _DequeAgenda:
    def __init__(self, *, lifo):
        self._items = deque()
        self._lifo = lifo

    def push(self, item):
        self._items.append(item)

    def pop(self):
        return self._items.pop() if self._lifo else self._items.popleft()

    def __len__(self):
        return len(self._items)


class _FailedCallback(RuleExecutionError):
    """A callback failure that was recorded before stopping the phase."""


def _evaluate(conditions, context):
    try:
        for condition in conditions:
            accepted = condition.evaluate(context)
            if type(accepted) is not bool:
                raise TypeError("Rule conditions must return bool.")
            if not accepted:
                return False
        return True
    except _FailedCallback:
        raise
    except Exception as error:
        raise RuleExecutionError(str(error)) from error


class _RuleLog:
    def __init__(self, stage, config, rules):
        self.stage = stage
        self.config = config
        self.counts = {rule.id: Counter() for rule in rules}
        self.elapsed = defaultdict(float)
        self.errors = []
        self.traces = []

    @contextmanager
    def measure(self, rule_id):
        if not self.config.profile_rule_time:
            yield
            return
        started = perf_counter()
        try:
            yield
        finally:
            self.elapsed[rule_id] += (perf_counter() - started) * 1000

    def statistics(self):
        return MappingProxyType(
            {
                key: RuleStatistics(
                    **counts,
                    elapsed_ms=self.elapsed[key] if self.config.profile_rule_time else None,
                )
                for key, counts in self.counts.items()
            }
        )

    def trace(self, event, rule_id=None, *, match=None, node_id=None, reason=None, attributes=None):
        if self.config.diagnostics_level is DiagnosticsLevel.DEBUG:
            self.traces.append(
                TraceEvent(
                    event,
                    self.stage,
                    rule_id,
                    match.node_ids if match else (() if node_id is None else (node_id,)),
                    match.derivation_ids if match else (),
                    reason,
                    {} if attributes is None else attributes,
                )
            )

    def record_error(self, error, *, rule_id=None, match=None, node_id=None):
        cause = (
            error.__cause__ if isinstance(error, RuleExecutionError) and error.__cause__ else error
        )
        self.errors.append(
            DiagnosticError(
                self.stage,
                type(cause).__name__,
                str(cause),
                rule_id,
                match,
                node_id,
            )
        )
        if rule_id is not None:
            self.counts[rule_id]["errors"] += 1
        self.trace("error", rule_id, match=match, node_id=node_id, reason=type(cause).__name__)

    def callback_error(self, error, rule_id, *, match=None, node_id=None):
        self.record_error(error, rule_id=rule_id, match=match, node_id=node_id)
        if self.config.rule_error_policy is RuleErrorPolicy.FAIL_FAST:
            raise _FailedCallback(str(error)) from error


class AnchorDetector:
    def detect(self, graph, *, runtime, static):
        log = _RuleLog("anchors", runtime.config, runtime.anchor_rules)
        counts = Counter()
        status = ExecutionStatus.SUCCESS

        try:
            for token in graph.tokens:
                node = graph.get_node(token.index)
                counts["examined_atoms"] += 1
                if not node.is_composable:
                    counts["blocked_atoms"] += 1
                    continue
                context = NodeContext(operand_view(node), static)
                matches = []
                for rule in runtime.anchor_rules:
                    stats = log.counts[rule.id]
                    stats["checks"] += 1
                    try:
                        with log.measure(rule.id):
                            accepted = node.type in rule.matcher.types and _evaluate(
                                rule.matcher.conditions, context
                            )
                    except RuleExecutionError as error:
                        log.callback_error(error, rule.id, node_id=node.id)
                        continue
                    if accepted:
                        matches.append(
                            AnchorMatch(
                                rule.id, rule.anchor_type, rule.is_candidate, rule.attributes
                            )
                        )
                    else:
                        stats["rejected"] += 1
                        log.trace("rejected", rule.id, node_id=node.id, reason="anchor_matcher")
                if matches:
                    graph.apply_anchor_matches(node.id, tuple(matches))
                    for match in matches:
                        log.counts[match.rule_id]["matched"] += 1
                        log.trace("anchor", match.rule_id, node_id=node.id)
        except _FailedCallback:
            status = ExecutionStatus.FAILED
        except Exception as error:  # noqa: BLE001 - phase failures produce FAILED.
            log.record_error(error)
            status = ExecutionStatus.FAILED
        else:
            if log.errors:
                status = ExecutionStatus.PARTIAL

        nodes = tuple(graph.get_node(token.index) for token in graph.tokens)
        primary = tuple(node.id for node in nodes if node.anchor_type is AnchorType.PRIMARY)
        secondary = tuple(node.id for node in nodes if node.anchor_type is AnchorType.SECONDARY)
        candidates = tuple(node.id for node in nodes if node.is_candidate)
        return AnchorDetectionResult(
            primary,
            secondary,
            candidates,
            AnchorDiagnostics(
                **counts,
                primary_count=len(primary),
                secondary_count=len(secondary),
                candidate_count=len(candidates),
                per_rule=log.statistics(),
                errors=tuple(log.errors),
                traces=tuple(log.traces),
            ),
            status,
        )


class IndexedCompositionMatcher:
    """Walk each position of an n-ary pattern outward through token indexes."""

    def enumerate(self, active_node_id, rule, graph, static):
        active = graph.get_node(active_node_id)
        if not active.is_composable or not graph.contains_anchor(active_node_id):
            return
        size = len(rule.pattern)
        for pivot, matcher in enumerate(rule.pattern):
            if active.type not in matcher.types:
                continue
            order = (pivot, *range(pivot - 1, -1, -1), *range(pivot + 1, size))
            selected = [None] * size

            def choices(position, pivot, selected):
                if position == pivot:
                    ids = (active_node_id,)
                elif position < pivot:
                    ids = graph._adjacent_ids(selected[position + 1].token_start, left=True)
                else:
                    ids = graph._adjacent_ids(selected[position - 1].token_end, left=False)
                for key in ids:
                    node = graph.get_node(key)
                    if not node.is_composable or node.type not in rule.pattern[position].types:
                        continue
                    start = min(node.start, active.start)
                    end = max(node.end, active.end)
                    if graph.boundaries.crosses(start, end) or graph.boundaries.is_blocked(
                        start, end
                    ):
                        continue
                    hypotheses = (
                        graph.get_derivations(key) if node.type is NodeType.SEQUENCE else (None,)
                    )
                    for hypothesis in hypotheses:
                        operand = operand_view(node, hypothesis)
                        if operand.is_composable and _evaluate(
                            rule.pattern[position].conditions, NodeContext(operand, static)
                        ):
                            yield operand

            # An explicit DFS stack supports arbitrary pattern arity.
            stack = [choices(pivot, pivot, selected)]
            while stack:
                level = len(stack) - 1
                operand = next(stack[-1], None)
                if operand is None:
                    stack.pop()
                    continue
                selected[order[level]] = operand
                if level + 1 < size:
                    stack.append(choices(order[level + 1], pivot, selected))
                    continue
                yield CompositionMatch(
                    tuple(item.node_id for item in selected),
                    tuple(item.hypothesis.id if item.hypothesis else None for item in selected),
                )


def _build_result(rule, context):
    attributes = dict(rule.attributes)
    if rule.attribute_builder is not None:
        try:
            dynamic = freeze_attributes(rule.attribute_builder.build(context))
            for key, value in dynamic.items():
                if key in attributes and canonical_json(attributes[key]) != canonical_json(value):
                    raise ValueError(f"Static and dynamic rule attributes disagree for {key!r}.")
                attributes[key] = value
        except Exception as error:
            raise RuleExecutionError(str(error)) from error
    return CompositionResult(attributes, rule.is_candidate, rule.is_composable)


@dataclass(frozen=True, slots=True)
class _CheckedMatcherCondition:
    check: object
    position: int

    def evaluate(self, context):
        return self.check(self.position, context.operand)


class CompositionEngine:
    def __init__(self, matcher, agenda_factory):
        self._matcher = matcher
        self._agenda_factory = agenda_factory
        self._prepared_agenda: ContextVar[tuple[DetectionRuntime, Agenda] | None] = ContextVar(
            "span_detection_agenda", default=None
        )

    def _new_agenda(self, strategy):
        try:
            agenda = self._agenda_factory(strategy)
            if (
                len(agenda)
                or not callable(getattr(agenda, "push", None))
                or not callable(getattr(agenda, "pop", None))
            ):
                raise TypeError("Agenda must be empty and implement push, pop and length.")
        except ConfigurationError:
            raise
        except Exception as error:
            raise ConfigurationError(f"Cannot prepare {strategy.value} agenda: {error}") from error
        return agenda

    @contextmanager
    def prepare_run(self, runtime: DetectionRuntime) -> Iterator[None]:
        """Validate and allocate the agenda before the detector starts processing text."""
        agenda = self._new_agenda(runtime.config.agenda_strategy)
        # Scope the agenda to this run, including nested calls on the same engine.
        token = self._prepared_agenda.set((runtime, agenda))
        try:
            yield
        finally:
            self._prepared_agenda.reset(token)

    def compose(self, graph, anchor_ids, *, runtime, static):
        prepared = self._prepared_agenda.get()
        agenda = (
            prepared[1]
            if prepared is not None and prepared[0] is runtime
            else self._new_agenda(runtime.config.agenda_strategy)
        )
        rules = runtime.composition_rules
        log = _RuleLog("composition", runtime.config, rules)
        initial_nodes = len(graph.nodes)
        started = perf_counter()
        counts = Counter()
        attempts = set()
        latest_enqueued = {}
        status = ExecutionStatus.SUCCESS
        reason = TerminationReason.CONVERGENCE

        def push(node):
            if node.revision > latest_enqueued.get(node.id, 0):
                agenda.push(AgendaItem(node.id, node.revision))
                latest_enqueued[node.id] = node.revision
                counts["peak_agenda_size"] = max(counts["peak_agenda_size"], len(agenda))

        try:
            for node_id in sorted(set(anchor_ids)):
                node = graph.get_node(node_id)
                if node.anchor_type is not None and node.is_composable:
                    push(node)
            while len(agenda):
                limit = runtime.config.max_agenda_steps
                if limit is not None and counts["agenda_steps"] >= limit:
                    status, reason = ExecutionStatus.PARTIAL, TerminationReason.MAX_AGENDA_STEPS
                    break
                item = agenda.pop()
                counts["agenda_steps"] += 1
                if item.revision < latest_enqueued[item.node_id]:
                    counts["stale_agenda_items"] += 1
                    log.trace("stale", node_id=item.node_id, reason="superseded_revision")
                    continue
                for rule in rules:
                    for match in self._matches(item.node_id, rule, graph, static, log):
                        operands = graph._selected_operands(match)
                        attempt = CompositionAttempt(
                            rule.id,
                            match.node_ids,
                            tuple(graph.get_node(key).revision for key in match.node_ids),
                            match.derivation_ids,
                        )
                        if attempt in attempts:
                            counts["skipped_attempts"] += 1
                            log.trace("cached", rule.id, match=match)
                            continue
                        attempts.add(attempt)
                        counts["attempted_compositions"] += 1
                        stats = log.counts[rule.id]
                        stats["checks"] += 1
                        rejection = self._limit_rejection(operands, runtime.config)
                        if rejection:
                            counts[rejection] += 1
                            stats["rejected"] += 1
                            log.trace("rejected", rule.id, match=match, reason=rejection)
                            continue
                        context = CompositionContext(match, operands, static)
                        try:
                            with log.measure(rule.id):
                                if not _evaluate(rule.conditions, context):
                                    stats["rejected"] += 1
                                    log.trace("rejected", rule.id, match=match, reason="condition")
                                    continue
                                result = _build_result(rule, context)
                        except RuleExecutionError as error:
                            log.callback_error(error, rule.id, match=match)
                            continue
                        update = graph.apply_composition(match, rule.id, result)
                        counts["successful_compositions"] += 1
                        stats["matched"] += 1
                        stats["nodes_created"] += update.node_created
                        stats["derivations_created"] += update.derivation_created
                        stats["duplicates"] += not update.derivation_created
                        counts["duplicate_derivations"] += not update.derivation_created
                        node = graph.get_node(update.node_id)
                        log.trace(
                            "composition" if update.changed else "duplicate",
                            rule.id,
                            match=match,
                            attributes={
                                "node_id": node.id,
                                "derivation_id": update.derivation_id,
                                "revision": node.revision,
                            },
                        )
                        if update.changed and node.is_composable:
                            push(node)
            else:
                if log.errors:
                    status, reason = ExecutionStatus.PARTIAL, TerminationReason.RULE_ERRORS_SKIPPED
        except _FailedCallback:
            status, reason = ExecutionStatus.FAILED, TerminationReason.INTERNAL_ERROR
        except Exception as error:  # noqa: BLE001 - phase failures produce FAILED.
            log.record_error(error)
            status, reason = ExecutionStatus.FAILED, TerminationReason.INTERNAL_ERROR

        nodes, derivations = graph.nodes, graph.derivations
        return CompositionExecutionResult(
            graph,
            status,
            CompositionDiagnostics(
                **counts,
                initial_node_count=initial_nodes,
                final_node_count=len(nodes),
                derivation_count=len(derivations),
                candidate_count=sum(node.is_candidate for node in nodes.values()),
                max_depth_reached=max((item.depth for item in derivations.values()), default=0),
                max_span_tokens_reached=max(
                    (node.token_end - node.token_start for node in nodes.values()), default=0
                ),
                elapsed_ms=(perf_counter() - started) * 1000,
                termination_reason=reason,
                per_rule=log.statistics(),
                errors=tuple(log.errors),
                traces=tuple(log.traces),
            ),
        )

    def _matches(self, active_id, rule, graph, static, log):
        checked = {}

        def accepts(position, operand):
            key = position, operand.node_id, operand.hypothesis.id if operand.hypothesis else None
            if key not in checked:
                try:
                    with log.measure(rule.id):
                        checked[key] = _evaluate(
                            rule.pattern[position].conditions, NodeContext(operand, static)
                        )
                except RuleExecutionError as error:
                    log.callback_error(error, rule.id, node_id=operand.node_id)
                    checked[key] = False
                if not checked[key]:
                    log.trace(
                        "operand_rejected",
                        rule.id,
                        node_id=operand.node_id,
                        reason="node_condition",
                    )
            return checked[key]

        # Install recovery at the individual callback so a generator can continue.
        pattern = tuple(
            replace(matcher, conditions=(_CheckedMatcherCondition(accepts, position),))
            if matcher.conditions
            else matcher
            for position, matcher in enumerate(rule.pattern)
        )
        yield from self._matcher.enumerate(active_id, replace(rule, pattern=pattern), graph, static)

    @staticmethod
    def _limit_rejection(operands, config):
        span = operands[-1].token_end - operands[0].token_start
        if config.max_span_tokens is not None and span > config.max_span_tokens:
            return "rejected_by_span_limit"
        depth = 1 + max(operand.depth for operand in operands)
        if config.max_composition_depth is not None and depth > config.max_composition_depth:
            return "rejected_by_depth_limit"
        return None
