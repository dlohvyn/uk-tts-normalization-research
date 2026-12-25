"""Profile graph cache contract without rebuilding full sentence grammars."""
import pynini
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.graph_utils import cached_graph


def test_multi_output_far_roundtrip(tmp_path):
    count = []
    def build():
        count.append(1)
        return pynini.cross("x", "one") | pynini.cross("x", "two")
    a = cached_graph(tmp_path, "candidate_test", False, build, optimize=False)
    b = cached_graph(tmp_path, "candidate_test", False, build, optimize=False)
    assert count == [1]
    assert set(rewrite.rewrites("x", a)) == set(rewrite.rewrites("x", b)) == {"one", "two"}
    assert len(list(tmp_path.glob("*.far"))) == 1


import pytest
from pynini.lib import pynutil
from nemo_text_processing.text_normalization.uk.sentence_candidates import extract_candidates


def _weighted_relation():
    # Duplicate derivation for one output, a higher-weight alternative,
    # a tie and a multi-token input with shared prefix.
    return (pynini.cross("x", "one") |
            pynutil.add_weight(pynini.cross("x", "one"), 3.0) |
            pynutil.add_weight(pynini.cross("x", "two"), 1.0) |
            pynutil.add_weight(pynini.cross("x", "three"), 1.0) |
            pynini.cross("x y", "one four"))


@pytest.mark.parametrize("raw", ["x", "x y"])
def test_prepared_memory_far_weighted_equivalence(tmp_path, raw):
    calls = []
    def build():
        calls.append(1)
        return _weighted_relation()
    original = _weighted_relation()
    memory = cached_graph(None, "weighted", False, build)
    exported = cached_graph(tmp_path, "weighted", False, build)
    loaded = cached_graph(tmp_path, "weighted", False, build)
    assert calls == [1, 1]
    def outputs(graph):
        return extract_candidates(rewrite.rewrite_lattice(raw, graph), 8)
    assert outputs(original) == outputs(memory) == outputs(exported) == outputs(loaded)
    if raw == "x":
        assert [(c.text, c.cost) for c in outputs(loaded)] == [
            ("one", 0.0), ("three", 1.0), ("two", 1.0)]
    def size(graph):
        return graph.num_states(), sum(graph.num_arcs(s) for s in graph.states())
    assert size(memory) == size(exported) == size(loaded)


def test_cache_without_optimization_has_no_hidden_export_optimization(tmp_path):
    memory = cached_graph(None, "raw", False, _weighted_relation, optimize=False)
    exported = cached_graph(tmp_path, "raw", False, _weighted_relation, optimize=False)
    loaded = cached_graph(tmp_path, "raw", False, _weighted_relation, optimize=False)
    assert memory.num_states() == exported.num_states() == loaded.num_states()
    assert sum(memory.num_arcs(s) for s in memory.states()) == sum(
        loaded.num_arcs(s) for s in loaded.states())
    for graph in (memory, exported, loaded):
        assert set(rewrite.rewrites("x", graph)) == {"one", "two", "three"}


def test_preparation_events_and_configured_cache(tmp_path, monkeypatch):
    import json
    from nemo_text_processing.text_normalization.uk.sentence_candidates import _cache_path
    log = tmp_path / "preparation.jsonl"
    cache = tmp_path / "far"
    monkeypatch.setenv("UK_TN_PREPARATION_LOG", str(log))
    monkeypatch.setenv("UK_TN_SENTENCE_CACHE_DIR", str(cache))
    assert _cache_path(None) == str(cache.resolve())
    assert _cache_path(tmp_path / "other") == str((tmp_path / "other").resolve())
    def build():
        return pynini.cross("x", "one")
    cached_graph(None, "profile_test", False, build)
    cached_graph(cache, "profile_test", False, build)
    cached_graph(cache, "profile_test", False, build)
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert [r["source"] for r in rows] == ["compile_memory", "compile_far", "far_load"]
    assert all(r["key"] == "profile_test" and r["seconds"] >= 0 and r["states"] > 0 for r in rows)
