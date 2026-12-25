"""Public value types and extension protocols for span detection."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Protocol

from ._immutable import empty_mapping, freeze_attributes

if TYPE_CHECKING:
    from .atomic import BoundaryIndex
    from .graph import SpanGraph

type JSONScalar = None | bool | int | float | str

type JSONValue = JSONScalar | list[JSONValue] | dict[str, JSONValue]

type FrozenJSON = JSONScalar | tuple[FrozenJSON, ...] | Mapping[str, FrozenJSON]

type Attributes = dict[str, JSONValue]

type ReadOnlyAttributes = Mapping[str, FrozenJSON]

type Interval = tuple[int, int]

type NodeId = int

type DerivationId = int

type RuleId = str


class NodeType(str, Enum):
    DIGIT = "DIGIT"
    WORD = "WORD"
    SYMBOL = "SYMBOL"
    SEQUENCE = "SEQUENCE"


class AnchorType(str, Enum):
    PRIMARY = "PRIMARY"
    SECONDARY = "SECONDARY"


class ExecutionStatus(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class TerminationReason(str, Enum):
    CONVERGENCE = "CONVERGENCE"
    MAX_AGENDA_STEPS = "MAX_AGENDA_STEPS"
    RULE_ERRORS_SKIPPED = "RULE_ERRORS_SKIPPED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class DiagnosticsLevel(str, Enum):
    BASIC = "BASIC"
    DEBUG = "DEBUG"


class AgendaStrategy(str, Enum):
    FIFO = "FIFO"
    LIFO = "LIFO"
    PRIORITY = "PRIORITY"


class DependencyPolicy(str, Enum):
    STRICT = "STRICT"
    SKIP_RULE = "SKIP_RULE"


class RuleErrorPolicy(str, Enum):
    FAIL_FAST = "FAIL_FAST"
    SKIP_ATTEMPT = "SKIP_ATTEMPT"


class DetectionError(Exception): ...


class InputValidationError(DetectionError): ...


class ConfigurationError(DetectionError): ...


class ExecutionError(DetectionError): ...


class RuleExecutionError(ExecutionError): ...


class GraphInvariantError(ExecutionError): ...


@dataclass(frozen=True, slots=True)
class LanguageSpan:
    start: int
    end: int
    language: str


@dataclass(frozen=True, slots=True)
class DetectionInput:
    text: str
    language: str | None = None
    language_spans: tuple[LanguageSpan, ...] = ()
    hard_boundaries: tuple[int, ...] = ()
    protected_ranges: tuple[Interval, ...] = ()


@dataclass(frozen=True, slots=True)
class DetectionConfig:
    rule_sets: tuple[str, ...] = ("common", "uk")
    feature_sets: tuple[str, ...] = ("common", "structural", "uk")
    enabled_rule_ids: tuple[RuleId, ...] | None = None
    disabled_rule_ids: tuple[RuleId, ...] = ()
    max_span_tokens: int | None = None
    max_composition_depth: int | None = None
    max_agenda_steps: int | None = None
    agenda_strategy: AgendaStrategy = AgendaStrategy.FIFO
    diagnostics_level: DiagnosticsLevel = DiagnosticsLevel.BASIC
    hard_boundary_chars: tuple[str, ...] = ("\n", "\r")
    dependency_policy: DependencyPolicy = DependencyPolicy.STRICT
    rule_error_policy: RuleErrorPolicy = RuleErrorPolicy.FAIL_FAST
    profile_rule_time: bool = False


@dataclass(frozen=True, slots=True)
class AtomicToken:
    index: int
    type: NodeType
    start: int
    end: int
    attributes: ReadOnlyAttributes = field(default_factory=empty_mapping)

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


class AtomicTokenizer(Protocol):
    def tokenize(self, text: str, *, boundaries: BoundaryIndex) -> tuple[AtomicToken, ...]: ...


@dataclass(frozen=True, slots=True)
class FeatureContext:
    source_text: str
    language: str | None
    language_spans: tuple[LanguageSpan, ...]
    config: DetectionConfig
    resources: ResourceView


class AtomicFeatureExtractor(Protocol):
    def extract(self, token: AtomicToken, context: FeatureContext) -> Attributes: ...


@dataclass(frozen=True, slots=True)
class FeatureProvider:
    id: str
    feature_set: str
    feature_keys: tuple[str, ...]
    extractor: AtomicFeatureExtractor
    required_resources: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnchorMatch:
    rule_id: RuleId
    anchor_type: AnchorType
    is_candidate: bool
    attributes: ReadOnlyAttributes

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


@dataclass(frozen=True, slots=True)
class Node:
    id: NodeId
    type: NodeType
    start: int
    end: int
    token_start: int
    token_end: int
    attributes: ReadOnlyAttributes = field(default_factory=empty_mapping)
    anchor_type: AnchorType | None = None
    is_composable: bool = True
    is_candidate: bool = False
    revision: int = 1
    min_depth: int = 0
    anchor_matches: tuple[AnchorMatch, ...] = ()
    is_protected: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


@dataclass(frozen=True, slots=True)
class Derivation:
    id: DerivationId
    parent_id: NodeId
    child_ids: tuple[NodeId, ...]
    child_derivation_ids: tuple[DerivationId | None, ...]
    rule_id: RuleId
    attributes: ReadOnlyAttributes
    is_candidate: bool
    is_composable: bool
    depth: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


@dataclass(frozen=True, slots=True)
class DerivationKey:
    rule_id: RuleId
    child_ids: tuple[NodeId, ...]
    child_derivation_ids: tuple[DerivationId | None, ...]
    attributes_key: str


@dataclass(frozen=True, slots=True)
class GraphValidationIssue:
    code: str
    message: str
    node_id: NodeId | None = None
    derivation_id: DerivationId | None = None


@dataclass(frozen=True, slots=True)
class GraphValidationResult:
    valid: bool
    issues: tuple[GraphValidationIssue, ...] = ()


@dataclass(frozen=True, slots=True)
class CompositionMatch:
    node_ids: tuple[NodeId, ...]
    derivation_ids: tuple[DerivationId | None, ...]


@dataclass(frozen=True, slots=True)
class CompositionResult:
    attributes: Attributes = field(default_factory=dict)
    is_candidate: bool = True
    is_composable: bool = True


@dataclass(frozen=True, slots=True)
class GraphUpdateResult:
    node_id: NodeId
    derivation_id: DerivationId
    node_created: bool
    derivation_created: bool
    changed: bool
    revision: int


class ResourceView(Protocol):
    def get(self, resource_id: str) -> FrozenJSON: ...
    def contains(self, resource_id: str) -> bool: ...


@dataclass(frozen=True, slots=True)
class RuleDependencies:
    required_features: tuple[str, ...] = ()
    required_resources: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StaticContext:
    source_text: str
    tokens: tuple[AtomicToken, ...]
    input_data: DetectionInput
    config: DetectionConfig
    boundaries: BoundaryIndex
    resources: ResourceView


@dataclass(frozen=True, slots=True)
class OperandView:
    # Stable information about the selected hypothesis, not mutable aggregate state.
    node_id: NodeId
    type: NodeType
    start: int
    end: int
    token_start: int
    token_end: int
    attributes: ReadOnlyAttributes
    anchor_type: AnchorType | None
    hypothesis: Derivation | None
    anchor_matches: tuple[AnchorMatch, ...] = ()

    _atomic_composable: bool = field(default=True, repr=False)

    @property
    def depth(self) -> int:
        return self.hypothesis.depth if self.hypothesis else 0

    @property
    def is_composable(self) -> bool:
        return self.hypothesis.is_composable if self.hypothesis else self._atomic_composable

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


@dataclass(frozen=True, slots=True)
class NodeContext:
    operand: OperandView
    static: StaticContext

    def surface(self) -> str:
        return self.static.source_text[self.operand.start : self.operand.end]


@dataclass(frozen=True, slots=True)
class CompositionContext:
    match: CompositionMatch
    operands: tuple[OperandView, ...]
    static: StaticContext

    def surface(self, position: int) -> str:
        operand = self.operands[position]
        return self.static.source_text[operand.start : operand.end]

    def gap(self, left_position: int) -> str:
        left, right = self.operands[left_position : left_position + 2]
        return self.static.source_text[left.end : right.start]


class NodeCondition(Protocol):
    def evaluate(self, context: NodeContext) -> bool: ...


class CompositionCondition(Protocol):
    def evaluate(self, context: CompositionContext) -> bool: ...


class AttributeBuilder(Protocol):
    def build(self, context: CompositionContext) -> Attributes: ...


@dataclass(frozen=True, slots=True)
class NodeMatcher:
    types: frozenset[NodeType]
    conditions: tuple[NodeCondition, ...] = ()


@dataclass(frozen=True, slots=True)
class AnchorRule:
    id: RuleId
    matcher: NodeMatcher
    anchor_type: AnchorType
    attributes: ReadOnlyAttributes = field(default_factory=empty_mapping)
    is_candidate: bool = False
    enabled: bool = True
    dependencies: RuleDependencies = field(default_factory=RuleDependencies)
    priority: int = 0


@dataclass(frozen=True, slots=True)
class CompositionRule:
    id: RuleId
    priority: int
    pattern: tuple[NodeMatcher, ...]
    conditions: tuple[CompositionCondition, ...] = ()
    attributes: ReadOnlyAttributes = field(default_factory=empty_mapping)
    attribute_builder: AttributeBuilder | None = None
    is_candidate: bool = True
    is_composable: bool = True
    enabled: bool = True
    dependencies: RuleDependencies = field(default_factory=RuleDependencies)


@dataclass(frozen=True, slots=True)
class DisabledRule:
    rule_id: RuleId
    missing_features: tuple[str, ...] = ()
    missing_resources: tuple[str, ...] = ()
    reason: str = ""


@dataclass(frozen=True, slots=True)
class DetectionRuntime:
    config: DetectionConfig
    anchor_rules: tuple[AnchorRule, ...]
    composition_rules: tuple[CompositionRule, ...]
    feature_providers: tuple[FeatureProvider, ...]
    resources: ResourceView
    disabled_rules: tuple[DisabledRule, ...] = ()


@dataclass(frozen=True, slots=True)
class DiagnosticError:
    stage: str
    error_type: str
    message: str
    rule_id: RuleId | None = None
    match: CompositionMatch | None = None
    node_id: NodeId | None = None


@dataclass(frozen=True, slots=True)
class RuleStatistics:
    checks: int = 0
    matched: int = 0
    nodes_created: int = 0
    derivations_created: int = 0
    duplicates: int = 0
    rejected: int = 0
    errors: int = 0
    elapsed_ms: float | None = None


@dataclass(frozen=True, slots=True)
class TraceEvent:
    event: str
    stage: str
    rule_id: RuleId | None = None
    node_ids: tuple[NodeId, ...] = ()
    derivation_ids: tuple[DerivationId | None, ...] = ()
    reason: str | None = None
    attributes: ReadOnlyAttributes = field(default_factory=empty_mapping)

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


@dataclass(frozen=True, slots=True)
class AnchorDiagnostics:
    examined_atoms: int = 0
    primary_count: int = 0
    secondary_count: int = 0
    candidate_count: int = 0
    blocked_atoms: int = 0
    per_rule: Mapping[RuleId, RuleStatistics] = field(default_factory=empty_mapping)
    errors: tuple[DiagnosticError, ...] = ()
    traces: tuple[TraceEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class CompositionDiagnostics:
    initial_node_count: int = 0
    final_node_count: int = 0
    derivation_count: int = 0
    candidate_count: int = 0
    agenda_steps: int = 0
    attempted_compositions: int = 0
    successful_compositions: int = 0
    skipped_attempts: int = 0
    stale_agenda_items: int = 0
    duplicate_derivations: int = 0
    rejected_by_span_limit: int = 0
    rejected_by_depth_limit: int = 0
    max_depth_reached: int = 0
    max_span_tokens_reached: int = 0
    peak_agenda_size: int = 0
    elapsed_ms: float = 0.0
    termination_reason: TerminationReason = TerminationReason.CONVERGENCE
    per_rule: Mapping[RuleId, RuleStatistics] = field(default_factory=empty_mapping)
    errors: tuple[DiagnosticError, ...] = ()
    traces: tuple[TraceEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class DetectionDiagnostics:
    input_length: int
    token_count: int
    anchor_count: int
    candidate_count: int
    anchor_detection: AnchorDiagnostics | None
    composition: CompositionDiagnostics | None
    stage_timings_ms: Mapping[str, float]
    total_elapsed_ms: float
    termination_reason: TerminationReason
    termination_reasons: tuple[TerminationReason, ...]
    disabled_rules: tuple[DisabledRule, ...] = ()
    errors: tuple[DiagnosticError, ...] = ()


@dataclass(frozen=True, slots=True)
class AnchorDetectionResult:
    primary_anchor_ids: tuple[NodeId, ...]
    secondary_anchor_ids: tuple[NodeId, ...]
    candidate_ids: tuple[NodeId, ...]
    diagnostics: AnchorDiagnostics
    status: ExecutionStatus = ExecutionStatus.SUCCESS


@dataclass(frozen=True, slots=True)
class AgendaItem:
    node_id: NodeId
    revision: int


@dataclass(frozen=True, slots=True)
class CompositionAttempt:
    rule_id: RuleId
    node_ids: tuple[NodeId, ...]
    node_revisions: tuple[int, ...]
    derivation_ids: tuple[DerivationId | None, ...]


class Agenda(Protocol):
    def push(self, item: AgendaItem) -> None: ...
    def pop(self) -> AgendaItem: ...
    def __len__(self) -> int: ...


type AgendaFactory = Callable[[AgendaStrategy], Agenda]


class CompositionMatcher(Protocol):
    def enumerate(
        self, active_node_id: NodeId, rule: CompositionRule, graph: SpanGraph, static: StaticContext
    ) -> Iterator[CompositionMatch]: ...


@dataclass(frozen=True, slots=True)
class CompositionExecutionResult:
    graph: SpanGraph
    status: ExecutionStatus
    diagnostics: CompositionDiagnostics


@dataclass(frozen=True, slots=True)
class StructuralHypothesis:
    derivation_id: DerivationId
    rule_id: RuleId
    attributes: ReadOnlyAttributes
    is_candidate: bool
    is_composable: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


@dataclass(frozen=True, slots=True)
class SpanCandidate:
    id: NodeId
    text: str
    start: int
    end: int
    token_start: int
    token_end: int
    attributes: ReadOnlyAttributes
    hypotheses: tuple[StructuralHypothesis, ...]
    anchor_matches: tuple[AnchorMatch, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", freeze_attributes(self.attributes))


@dataclass(frozen=True, slots=True)
class DetectionResult:
    source_text: str
    tokens: tuple[AtomicToken, ...]
    graph: SpanGraph | None
    anchor_ids: tuple[NodeId, ...]
    candidate_ids: tuple[NodeId, ...]
    status: ExecutionStatus
    diagnostics: DetectionDiagnostics
    candidates: tuple[SpanCandidate, ...] = ()

    def get_candidates(self) -> tuple[SpanCandidate, ...]:
        if self.status is ExecutionStatus.FAILED:
            raise ExecutionError("Failed detection is not a valid candidate source")
        return self.candidates


class SpanDetectionMethod(Protocol):
    def detect(self, input_data: DetectionInput, config: DetectionConfig) -> DetectionResult: ...
