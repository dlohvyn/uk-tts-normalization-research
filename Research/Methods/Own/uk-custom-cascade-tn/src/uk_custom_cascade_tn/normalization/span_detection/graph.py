"""Indexed span DAG and its checked mutation operations."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import replace
from itertools import pairwise
from types import MappingProxyType

from ._immutable import canonical_json, freeze_attributes
from .atomic import BoundaryIndex
from .contracts import (
    AnchorMatch,
    AnchorType,
    AtomicToken,
    CompositionMatch,
    CompositionResult,
    Derivation,
    DerivationKey,
    ExecutionError,
    GraphInvariantError,
    GraphUpdateResult,
    GraphValidationIssue,
    GraphValidationResult,
    Interval,
    Node,
    NodeType,
    OperandView,
)


def _snapshot(index):
    return MappingProxyType({key: frozenset(values) for key, values in index.items()})


class SpanGraph:
    def __init__(
        self, source_text: str, tokens: tuple[AtomicToken, ...], boundaries: BoundaryIndex
    ):
        self._source_text = source_text
        self._tokens = tuple(tokens)
        self._boundaries = boundaries
        self._nodes = {}
        self._derivations = {}
        self._by_start = defaultdict(set)
        self._by_end = defaultdict(set)
        self._by_interval = {}
        self._by_token_start = defaultdict(set)
        self._by_token_end = defaultdict(set)
        self._by_parent = defaultdict(set)
        self._by_child = defaultdict(set)
        self._derivation_keys = {}
        self._anchor_tokens = set()
        self._sealed = False

    @property
    def source_text(self) -> str:
        return self._source_text

    @property
    def tokens(self) -> tuple[AtomicToken, ...]:
        return self._tokens

    @property
    def boundaries(self) -> BoundaryIndex:
        return self._boundaries

    @property
    def nodes(self) -> Mapping[int, Node]:
        return MappingProxyType(self._nodes.copy())

    @property
    def derivations(self) -> Mapping[int, Derivation]:
        return MappingProxyType(self._derivations.copy())

    @property
    def nodes_by_start(self) -> Mapping[int, frozenset[int]]:
        return _snapshot(self._by_start)

    @property
    def nodes_by_end(self) -> Mapping[int, frozenset[int]]:
        return _snapshot(self._by_end)

    @property
    def nodes_by_interval(self) -> Mapping[Interval, int]:
        return MappingProxyType(self._by_interval.copy())

    @property
    def nodes_by_token_start(self) -> Mapping[int, frozenset[int]]:
        return _snapshot(self._by_token_start)

    @property
    def nodes_by_token_end(self) -> Mapping[int, frozenset[int]]:
        return _snapshot(self._by_token_end)

    @property
    def derivations_by_parent(self) -> Mapping[int, frozenset[int]]:
        return _snapshot(self._by_parent)

    @property
    def derivations_by_child(self) -> Mapping[int, frozenset[int]]:
        return _snapshot(self._by_child)

    def get_node(self, node_id: int) -> Node:
        return self._nodes[node_id]

    def get_surface(self, node_id: int) -> str:
        node = self.get_node(node_id)
        return self._source_text[node.start : node.end]

    def get_derivation(self, derivation_id: int) -> Derivation:
        return self._derivations[derivation_id]

    def get_derivations(self, node_id: int) -> tuple[Derivation, ...]:
        self.get_node(node_id)
        return tuple(self._derivations[key] for key in sorted(self._by_parent.get(node_id, ())))

    def get_children(self, node_id: int, *, derivation_id: int | None = None) -> tuple[Node, ...]:
        if derivation_id is not None:
            derivation = self.get_derivation(derivation_id)
            if derivation.parent_id != node_id:
                raise ValueError("Derivation does not belong to the requested parent.")
            return tuple(self.get_node(key) for key in derivation.child_ids)
        return self._ordered_nodes(
            key for derivation in self.get_derivations(node_id) for key in derivation.child_ids
        )

    def get_parents(self, node_id: int) -> tuple[Node, ...]:
        self.get_node(node_id)
        return self._ordered_nodes(
            self._derivations[key].parent_id for key in self._by_child.get(node_id, ())
        )

    def _ordered_nodes(self, ids):
        nodes = (self._nodes[key] for key in set(ids))
        return tuple(sorted(nodes, key=lambda node: (node.start, node.end, node.id)))

    def _adjacent_ids(self, token_offset, *, left):
        index = self._by_token_end if left else self._by_token_start
        return tuple(sorted(index.get(token_offset, ())))

    def contains_anchor(self, node_id: int) -> bool:
        node = self.get_node(node_id)
        return any(
            index in self._anchor_tokens for index in range(node.token_start, node.token_end)
        )

    @property
    def is_sealed(self) -> bool:
        return self._sealed

    def seal(self) -> None:
        self._sealed = True

    def _require_open(self):
        if self._sealed:
            raise ExecutionError("The span graph is sealed.")

    def _index_node(self, node):
        self._nodes[node.id] = node
        self._by_start[node.start].add(node.id)
        self._by_end[node.end].add(node.id)
        self._by_interval[node.start, node.end] = node.id
        self._by_token_start[node.token_start].add(node.id)
        self._by_token_end[node.token_end].add(node.id)

    def add_atomic_node(self, token: AtomicToken) -> int:
        self._require_open()
        index = len(self._nodes)
        if (
            not isinstance(token, AtomicToken)
            or type(token.index) is not int
            or token.index != index
            or index >= len(self._tokens)
            or self._tokens[index] != token
            or not isinstance(token.type, NodeType)
            or token.type is NodeType.SEQUENCE
            or type(token.start) is not int
            or type(token.end) is not int
            or not 0 <= token.start < token.end <= len(self._source_text)
            or self._boundaries.crosses(token.start, token.end)
        ):
            raise GraphInvariantError("Invalid atomic token or insertion order.")
        last_end = self._tokens[index - 1].end if index else 0
        surface = self._source_text[token.start : token.end]
        gap = self._source_text[last_end : token.start]
        if (
            token.start < last_end
            or any(char.isspace() for char in surface)
            or (gap and not gap.isspace())
        ):
            raise GraphInvariantError("Atomic intervals must preserve all non-whitespace text.")
        self._index_node(
            Node(
                token.index,
                token.type,
                token.start,
                token.end,
                token.index,
                token.index + 1,
                token.attributes,
                is_composable=not self._boundaries.is_blocked(token.start, token.end),
                is_protected=self._boundaries.is_protected(token.start, token.end),
            )
        )
        return token.index

    def apply_anchor_matches(self, node_id: int, matches: tuple[AnchorMatch, ...]) -> Node:
        self._require_open()
        node = self.get_node(node_id)
        matches = tuple(matches)
        if node.type is NodeType.SEQUENCE or not node.is_composable:
            raise GraphInvariantError("Anchors require a composable atomic node.")
        if node.anchor_matches == matches:
            return node
        if self._derivations or node.anchor_matches:
            raise GraphInvariantError("Anchor matches must be assigned once before composition.")
        ids = set()
        for match in matches:
            if (
                not isinstance(match, AnchorMatch)
                or not isinstance(match.anchor_type, AnchorType)
                or type(match.is_candidate) is not bool
                or type(match.rule_id) is not str
                or not match.rule_id
                or match.rule_id in ids
            ):
                raise GraphInvariantError("Malformed or duplicate anchor match.")
            ids.add(match.rule_id)
        updated = replace(
            node,
            anchor_type=(
                AnchorType.PRIMARY
                if any(item.anchor_type is AnchorType.PRIMARY for item in matches)
                else AnchorType.SECONDARY
            ),
            is_candidate=any(item.is_candidate for item in matches),
            anchor_matches=matches,
            revision=node.revision + 1,
        )
        self._nodes[node_id] = updated
        self._anchor_tokens.add(node.token_start)
        return updated

    def _selected_operands(self, match):
        if (
            not isinstance(match, CompositionMatch)
            or len(match.node_ids) < 2
            or len(match.node_ids) != len(match.derivation_ids)
        ):
            raise GraphInvariantError("Composition requires two or more selected children.")
        operands = []
        for node_id, derivation_id in zip(match.node_ids, match.derivation_ids):
            if type(node_id) is not int or node_id not in self._nodes:
                raise GraphInvariantError("Unknown child node.")
            node = self._nodes[node_id]
            hypothesis = None
            if node.type is NodeType.SEQUENCE:
                if type(derivation_id) is not int or derivation_id not in self._derivations:
                    raise GraphInvariantError("Composite child requires a selected derivation.")
                hypothesis = self._derivations[derivation_id]
                if hypothesis.parent_id != node_id:
                    raise GraphInvariantError("Selected derivation belongs to another node.")
            elif derivation_id is not None:
                raise GraphInvariantError("An atomic child cannot reference a derivation.")
            operand = operand_view(node, hypothesis)
            if not operand.is_composable:
                raise GraphInvariantError("Selected child is not composable.")
            operands.append(operand)
        if any(left.token_end != right.token_start for left, right in pairwise(operands)):
            raise GraphInvariantError("Children must be ordered and token-contiguous.")
        start, end = operands[0].start, operands[-1].end
        if self._boundaries.crosses(start, end) or self._boundaries.is_blocked(start, end):
            raise GraphInvariantError("Composition crosses a boundary or blocked range.")
        if not any(self.contains_anchor(node_id) for node_id in match.node_ids):
            raise GraphInvariantError("Composition is not reachable from an anchor.")
        return tuple(operands)

    def apply_composition(
        self, match: CompositionMatch, rule_id: str, result: CompositionResult
    ) -> GraphUpdateResult:
        self._require_open()
        if len(self._nodes) < len(self._tokens):
            raise GraphInvariantError("Finish atomic initialization before composing.")
        if (
            type(rule_id) is not str
            or not rule_id
            or not isinstance(result, CompositionResult)
            or type(result.is_candidate) is not bool
            or type(result.is_composable) is not bool
        ):
            raise GraphInvariantError("Invalid composition result or rule ID.")
        operands = self._selected_operands(match)
        try:
            attrs = freeze_attributes(result.attributes)
            attrs_key = canonical_json(attrs)
        except (TypeError, ValueError, RecursionError) as error:
            raise GraphInvariantError(f"Invalid derivation attributes: {error}") from error

        first, last = operands[0], operands[-1]
        interval = first.start, last.end
        existing = self._by_interval.get(interval)
        depth = 1 + max(operand.depth for operand in operands)
        key = DerivationKey(rule_id, tuple(match.node_ids), tuple(match.derivation_ids), attrs_key)
        duplicate = self._derivation_keys.get(key)
        if duplicate is not None:
            previous = self._derivations[duplicate]
            if (
                previous.parent_id,
                previous.depth,
                previous.is_candidate,
                previous.is_composable,
            ) != (existing, depth, result.is_candidate, result.is_composable):
                raise GraphInvariantError("A duplicate derivation disagrees with its stored state.")
            return GraphUpdateResult(
                existing, duplicate, False, False, False, self._nodes[existing].revision
            )

        if existing is None:
            node = Node(
                len(self._nodes),
                NodeType.SEQUENCE,
                *interval,
                first.token_start,
                last.token_end,
                is_candidate=result.is_candidate,
                is_composable=result.is_composable,
                min_depth=depth,
            )
        else:
            previous = self._nodes[existing]
            node = replace(
                previous,
                revision=previous.revision + 1,
                is_candidate=previous.is_candidate or result.is_candidate,
                is_composable=previous.is_composable or result.is_composable,
                min_depth=min(previous.min_depth, depth),
            )
        derivation = Derivation(
            len(self._derivations),
            node.id,
            key.child_ids,
            key.child_derivation_ids,
            rule_id,
            attrs,
            result.is_candidate,
            result.is_composable,
            depth,
        )

        # All inputs and snapshots are validated before any index changes.
        if existing is None:
            self._index_node(node)
        else:
            self._nodes[node.id] = node
        self._derivations[derivation.id] = derivation
        self._derivation_keys[key] = derivation.id
        self._by_parent[node.id].add(derivation.id)
        for child_id in derivation.child_ids:
            self._by_child[child_id].add(derivation.id)
        return GraphUpdateResult(
            node.id, derivation.id, existing is None, True, True, node.revision
        )

    def validate(self) -> GraphValidationResult:
        """Replay in ID order, then compare the independently rebuilt graph and indexes."""
        try:
            replay = GraphBuilder().build(
                self._source_text, self._tokens, boundaries=self._boundaries
            )
            for token in self._tokens:
                node = self._nodes[token.index]
                if node.anchor_matches:
                    replay.apply_anchor_matches(node.id, node.anchor_matches)
            for _, derivation in sorted(self._derivations.items()):
                replay.apply_composition(
                    CompositionMatch(derivation.child_ids, derivation.child_derivation_ids),
                    derivation.rule_id,
                    CompositionResult(
                        derivation.attributes, derivation.is_candidate, derivation.is_composable
                    ),
                )
        except (GraphInvariantError, KeyError) as error:
            return GraphValidationResult(
                False, (GraphValidationIssue("INVALID_GRAPH", str(error)),)
            )
        issues = tuple(
            GraphValidationIssue("INCONSISTENT_STATE", f"{name} differs from replayed state.")
            for name in (
                "_nodes",
                "_derivations",
                "_by_start",
                "_by_end",
                "_by_interval",
                "_by_token_start",
                "_by_token_end",
                "_by_parent",
                "_by_child",
                "_derivation_keys",
                "_anchor_tokens",
            )
            if getattr(self, name) != getattr(replay, name)
        )
        return GraphValidationResult(not issues, issues)


def operand_view(node, hypothesis=None):
    return OperandView(
        node.id,
        node.type,
        node.start,
        node.end,
        node.token_start,
        node.token_end,
        node.attributes,
        node.anchor_type,
        hypothesis,
        node.anchor_matches,
        node.is_composable if hypothesis is None else True,
    )


class GraphBuilder:
    def build(
        self, source_text: str, tokens: tuple[AtomicToken, ...], *, boundaries: BoundaryIndex
    ) -> SpanGraph:
        graph = SpanGraph(source_text, tokens, boundaries)
        for token in graph.tokens:
            graph.add_atomic_node(token)
        end = graph.tokens[-1].end if graph.tokens else 0
        tail = source_text[end:]
        if tail and not tail.isspace():
            raise GraphInvariantError("Atomic tokenization omitted trailing non-whitespace text.")
        return graph
