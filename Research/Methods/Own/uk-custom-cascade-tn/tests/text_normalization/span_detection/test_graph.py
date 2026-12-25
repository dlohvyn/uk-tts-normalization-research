from collections.abc import Mapping

import pytest

from uk_custom_cascade_tn.normalization.span_detection import (
    AnchorMatch,
    AnchorType,
    BoundaryBuilder,
    CompositionMatch,
    CompositionResult,
    DetectionConfig,
    DetectionInput,
    ExecutionError,
    GraphBuilder,
    GraphInvariantError,
    UnicodeAtomicTokenizer,
)


def build_graph(source):
    boundaries = BoundaryBuilder().build(DetectionInput(source), DetectionConfig())
    tokens = UnicodeAtomicTokenizer().tokenize(source, boundaries=boundaries)
    return GraphBuilder().build(source, tokens, boundaries=boundaries)


def test_checked_updates_deduplicate_and_keep_selected_provenance():
    graph = build_graph("1 2 3")
    graph.apply_anchor_matches(0, (AnchorMatch("digit", AnchorType.PRIMARY, True, {}),))
    with pytest.raises(GraphInvariantError, match="anchor"):
        graph.apply_composition(CompositionMatch((1, 2), (None, None)), "pair", CompositionResult())
    with pytest.raises(GraphInvariantError, match="contiguous"):
        graph.apply_composition(CompositionMatch((0, 2), (None, None)), "pair", CompositionResult())

    pair = CompositionMatch((0, 1), (None, None))
    attributes = {"b": [1], "a": {"value": 1}}
    first = graph.apply_composition(pair, "pair", CompositionResult(attributes, False, True))
    snapshot = graph.get_node(first.node_id)
    attributes["b"].append(2)
    duplicate = graph.apply_composition(
        pair, "pair", CompositionResult({"a": {"value": 1}, "b": [1]}, False, True)
    )
    assert not duplicate.changed and duplicate.revision == 1
    assert first.derivation_id == duplicate.derivation_id
    stored = graph.get_derivation(first.derivation_id)
    assert isinstance(stored.attributes["a"], Mapping)
    assert stored.attributes["b"] == (1,)
    with pytest.raises(TypeError):
        stored.attributes["a"]["value"] = 10

    second = graph.apply_composition(
        pair, "pair", CompositionResult({"a": {"value": 1.0}, "b": [1]}, True, False)
    )
    assert second.changed and not second.node_created and second.revision == 2
    assert second.node_id == first.node_id
    assert not snapshot.is_candidate and snapshot.revision == 1
    assert (
        graph.get_node(second.node_id).is_candidate and graph.get_node(second.node_id).is_composable
    )

    with pytest.raises(GraphInvariantError, match="not composable"):
        graph.apply_composition(
            CompositionMatch((second.node_id, 2), (second.derivation_id, None)),
            "long",
            CompositionResult(),
        )
    with pytest.raises(GraphInvariantError, match="disagrees"):
        graph.apply_composition(
            pair, "pair", CompositionResult({"a": {"value": 1.0}, "b": [1]}, False, True)
        )

    outer = graph.apply_composition(
        CompositionMatch((first.node_id, 2), (first.derivation_id, None)),
        "long",
        CompositionResult(),
    )
    direct = graph.apply_composition(
        CompositionMatch((0, 1, 2), (None, None, None)), "direct", CompositionResult()
    )
    assert graph.get_derivation(outer.derivation_id).depth == 2
    assert graph.get_derivation(outer.derivation_id).child_derivation_ids == (
        first.derivation_id,
        None,
    )
    assert graph.get_node(direct.node_id).min_depth == 1
    assert graph.get_surface(outer.node_id) == "1 2 3"
    assert graph.nodes_by_interval[0, 5] == outer.node_id == direct.node_id
    assert (
        graph.nodes_by_start[0]
        == graph.nodes_by_token_start[0]
        == {0, first.node_id, outer.node_id}
    )
    assert graph.nodes_by_end[5] == graph.nodes_by_token_end[3] == {2, outer.node_id}
    assert graph.derivations_by_child[first.node_id] == {outer.derivation_id}
    assert graph.derivations_by_parent[outer.node_id] == {outer.derivation_id, direct.derivation_id}
    assert [
        node.id for node in graph.get_children(outer.node_id, derivation_id=outer.derivation_id)
    ] == [first.node_id, 2]
    assert [node.id for node in graph.get_children(outer.node_id)] == [0, first.node_id, 1, 2]
    assert [node.id for node in graph.get_parents(0)] == [first.node_id, outer.node_id]
    assert graph.validate().valid

    graph.seal()
    graph.seal()
    assert graph.is_sealed and graph.validate().valid
    for change in (
        lambda: graph.add_atomic_node(graph.tokens[0]),
        lambda: graph.apply_anchor_matches(0, ()),
        lambda: graph.apply_composition(pair, "pair", CompositionResult()),
    ):
        with pytest.raises(ExecutionError, match="sealed"):
            change()
    with pytest.raises(TypeError):
        graph.nodes[0] = graph.get_node(0)


def test_invalid_updates_rollback_and_reference_validation():
    graph = build_graph("1 2 3")
    graph.apply_anchor_matches(0, (AnchorMatch("digit", AnchorType.SECONDARY, False, {}),))
    pair = CompositionMatch((0, 1), (None, None))
    circular = []
    circular.append(circular)
    before = graph.nodes_by_token_end
    for attrs in ({"loop": circular}, {"number": float("nan")}, {1: "non-string key"}):
        with pytest.raises(GraphInvariantError, match="attributes"):
            graph.apply_composition(pair, "pair", CompositionResult(attrs))
        assert graph.nodes_by_token_end == before
        assert not graph.derivations
        assert graph.validate().valid
    update = graph.apply_composition(pair, "pair", CompositionResult())
    assert (update.node_id, update.derivation_id) == (3, 0)
    with pytest.raises(GraphInvariantError, match="atomic"):
        graph.apply_composition(CompositionMatch((0, 1), (0, None)), "bad", CompositionResult())
    with pytest.raises(GraphInvariantError, match="requires a selected derivation"):
        graph.apply_composition(CompositionMatch((3, 2), (None, None)), "bad", CompositionResult())
    assert graph.validate().valid
