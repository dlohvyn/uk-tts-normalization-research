"""Request-scoped references used by the TN component contracts."""

from dataclasses import dataclass
from typing import Literal, Protocol

from ...contracts import NormalizationCompatibilityError, ProcessingWarning
from ...span_detection.contracts import DerivationId, NodeId, RuleId
from .context import SnapshotRef


@dataclass(frozen=True, slots=True)
class NodeRef:
    snapshot: SnapshotRef
    node_id: NodeId
    kind: Literal["node"] = "node"


@dataclass(frozen=True, slots=True)
class AnchorRef:
    snapshot: SnapshotRef
    node_id: NodeId
    rule_id: RuleId
    kind: Literal["anchor"] = "anchor"


@dataclass(frozen=True, slots=True)
class DerivationRef:
    snapshot: SnapshotRef
    node_id: NodeId
    derivation_id: DerivationId
    kind: Literal["derivation"] = "derivation"


type StructuralRef = NodeRef | AnchorRef | DerivationRef


@dataclass(frozen=True, slots=True)
class HypothesisRef:
    snapshot: SnapshotRef
    candidate_id: str
    hypothesis_id: str


@dataclass(frozen=True, slots=True)
class PublishedHypothesis[H]:
    ref: HypothesisRef
    hypothesis: H


type RunStatus = Literal["success", "partial", "failed"]


@dataclass(frozen=True, slots=True, kw_only=True)
class ComponentResult:
    snapshot: SnapshotRef
    status: RunStatus
    reason: str | None = None
    warnings: tuple[ProcessingWarning, ...] = ()


class Component(Protocol):
    @property
    def method_id(self) -> str: ...

    @property
    def version(self) -> str: ...


class GraphConsumer(Component, Protocol):
    @property
    def requires_graph(self) -> bool: ...


def invalid_handoff(message: str) -> NormalizationCompatibilityError:
    return NormalizationCompatibilityError("INVALID_TN_HANDOFF", message)
