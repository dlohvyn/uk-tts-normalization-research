"""Stage boundaries and compatibility of the packaged normalization pipeline."""
from types import SimpleNamespace

import pytest

from uk_tn_runtime import HybridRuntime, RuntimeConfig
from uk_tn_runtime import cli, runtime as rt
from uk_tn_runtime import (
    compound_composition, compound_quantities, lexical_context, math_realization,
    measure_realization, quantity_realization, temporal_realization,
)


def test_cli_preserves_defaults_and_maps_inverted_switches():
    parser = cli.build_parser()
    assert cli.runtime_config(parser.parse_args([])) == RuntimeConfig()
    args = parser.parse_args([
        "--mode", "hybrid_spacy_pll", "--semantic-head", "head.json",
        "--allow-download", "--separate-backbone", "--math-realization",
        "--format-locale", "uk-UA", "--protect", "0:1", "--json", "5",
    ])
    assert cli.runtime_config(args) == RuntimeConfig(
        mode="hybrid_spacy_pll", semantic_head_path="head.json", math_realization=True,
        shared_backbone=False, local_files_only=False,
    )


def test_hybrid_selects_once_with_independent_analysis_budget(monkeypatch):
    config = RuntimeConfig(mode="hybrid_pll", semantic_head_path="unused", max_candidates=2)
    providers = SimpleNamespace(semantic=None, score=None)
    runtime = HybridRuntime(config, providers=providers)
    analysis = object()
    calls = []

    def analyze(text, **options):
        calls.append(("analysis", options["max_candidates"]))
        return analysis

    def select(source, selector):
        assert source is analysis
        calls.append(("selection", selector.max_candidates))
        return rt.SelectionResult("два", ())

    monkeypatch.setattr(rt.hypothesis_analysis, "analyze_sentence", analyze)
    monkeypatch.setattr(rt, "normalize_contextual", lambda *a, **kw: pytest.fail("extra rule selection"))
    monkeypatch.setattr(rt, "select_analysis", select)
    result = runtime.normalize("2", include_analysis=True)
    assert calls == [("analysis", 32), ("selection", 2)]
    assert result.text == "два" and result.analysis is analysis
    assert result.initial_analysis is None


def test_locked_rules_never_select_without_protection(monkeypatch):
    source = object()
    calls = []

    def select(analysis, selector):
        assert isinstance(selector, rt.ProtectedSelector)
        calls.append("selected")
        return rt.SelectionResult("007", ())

    def verify(analysis, result, protected):
        assert analysis is source and protected[0].surface == result.text
        calls.append("verified")

    monkeypatch.setattr(rt.hypothesis_analysis, "analyze_sentence", lambda *a, **kw: source)
    monkeypatch.setattr(rt, "normalize_contextual", lambda *a, **kw: pytest.fail("unprotected selection"))
    monkeypatch.setattr(rt, "select_analysis", select)
    monkeypatch.setattr(rt, "verify_protected_selection", verify)
    locks = [rt.ProtectedSpan(0, 3, "007")]
    assert HybridRuntime().normalize("007", protected_spans=locks).text == "007"
    assert calls == ["selected", "verified"]


def test_realization_order_diagnostics_and_final_verification(monkeypatch):
    config = RuntimeConfig(
        mode="hybrid_spacy_pll", semantic_head_path="unused", temporal_realization=True,
        quantity_realization=True, compound_composition=True, compound_quantities=True,
        measure_realization=True, math_realization=True, lexical_context=True,
    )
    runtime = HybridRuntime(config, providers=SimpleNamespace(parse=None))
    initial = rt._Selection((), rt.SelectionResult("0", ()))
    monkeypatch.setattr(runtime, "_analyze_and_select", lambda *args: ((), initial))

    def stage(name):
        def run(analysis, result, *args, **kwargs):
            assert result.text == str(len(analysis))
            current = name
            if kwargs.get("realizer") is quantity_realization.realize_standard:
                current = "quantity"
            return analysis + (current,), rt.SelectionResult(str(len(analysis) + 1), ()), (current,)
        return run

    monkeypatch.setattr(temporal_realization, "realize_selection", stage("temporal"))
    monkeypatch.setattr(compound_composition, "compose_selection", stage("composition"))
    monkeypatch.setattr(compound_quantities, "realize", stage("compound"))
    monkeypatch.setattr(measure_realization, "realize", stage("measure"))
    monkeypatch.setattr(math_realization, "realize", stage("math"))
    monkeypatch.setattr(lexical_context, "refine", stage("lexical"))
    verified = []
    monkeypatch.setattr(rt, "verify_protected_selection", lambda a, r, p: verified.append(r.text))
    result = runtime.normalize("7", protected_spans=[rt.ProtectedSpan(0, 1, "7")], include_analysis=True)
    assert result.initial_analysis == ()
    assert result.analysis == ("temporal", "quantity", "composition", "compound", "measure", "math", "lexical")
    assert verified == ["7"]
    assert result.quantity_realizations == ("quantity",)
    assert result.compound_quantity_realizations == ("compound",)
    assert result.lexical_resolutions == ("lexical",)
