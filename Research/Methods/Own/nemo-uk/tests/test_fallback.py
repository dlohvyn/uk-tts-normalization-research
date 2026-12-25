"""ARCH-04: provider-neutral packets, fail-closed fallback and dev metrics."""
from dataclasses import replace
import importlib.util
from pathlib import Path
import pytest

from nemo_text_processing.text_normalization.uk.contracts import Span, surface_components
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    FallbackResponse, plan_fallback, apply_fallback, resolve_fallback,
    select_analysis, normalize_contextual,
)
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import (
    AnalysisResult, ClassificationPath, Alternative,
)


def synthetic(label="", primary="TIME"):
    surface = "2:30"
    text = label + surface
    span = Span(len(label), len(text), surface, primary, "classified", "value")
    specs = (("TIME", None, "друга година тридцять хвилин"),
             ("DURATION", "HM", "дві години тридцять хвилин"),
             ("DURATION", "MS", "дві хвилини тридцять секунд"))
    alternatives = tuple(Alternative(i, replace(span, semiotic_class=k), mode,
        (Candidate(t, 0),), (0,) if k == primary else (), "classifier" if k == primary else "explicit_probe", False)
        for i, (k, mode, t) in enumerate(specs))
    return AnalysisResult(text, "strict", None,
        (ClassificationPath(0, 1, True, (span,)),), alternatives, False, False, 0, 0)


def test_components_lossless():
    span = Span(10, 18, "−01,50 кг", "MEASURE", "hypothesis", "value")
    # 9 code points: sign, digits, comma, digits, space, letters.
    span = replace(span, end=10+len(span.surface))
    parts = surface_components(span)
    assert "".join(p.surface for p in parts) == span.surface
    assert [p.surface for p in parts] == ["−", "01", ",", "50", " ", "кг"]
    assert parts[1].start == 11 and parts[-1].end == span.end


def test_packet_and_provenance():
    a = synthetic()
    s = select_analysis(a)
    p = plan_fallback(a, s)
    assert p.eligible_count == 1 and p.deferred_count == 0
    r = p.requests[0]
    assert r == plan_fallback(a, s).requests[0]
    assert len(r.request_id) == 64
    assert r.profile == "strict"
    assert r.options[0].path_ids == (0,)
    assert r.options[1].source == "explicit_probe"
    assert r.options[2].interpretation == "MS"
    assert r.options[2].verbalization_cost == 0


def test_context_constraint():
    a = synthetic("Тривалість: ")
    r = plan_fallback(a, select_analysis(a)).requests[0]
    assert {o.semiotic_class for o in r.options} == {"DURATION"}
    assert {o.interpretation for o in r.options} == {"HM", "MS"}
    assert r.left_context == "Тривалість: "


def test_no_provider_no_change():
    a = synthetic()
    s = select_analysis(a)
    outcome = resolve_fallback(a, s)
    assert outcome.status == "planned" and outcome.selection == s


def test_closed_set_success():
    a = synthetic()
    s = select_analysis(a)
    class Resolver:
        def resolve_batch(self, requests):
            r = requests[0]
            choice = next(o for o in r.options if o.interpretation == "MS")
            return (FallbackResponse(r.request_id, choice.candidate_id),)
    outcome = resolve_fallback(a, s, Resolver())
    assert outcome.status == "completed" and outcome.resolved_count == 1
    assert outcome.selection.text == "дві хвилини тридцять секунд"


def test_abstaining_provider():
    a = synthetic()
    s = select_analysis(a)
    class Resolver:
        def resolve_batch(self, requests):
            return tuple(FallbackResponse(r.request_id, None) for r in requests)
    outcome = resolve_fallback(a, s, Resolver())
    assert outcome.status == "completed" and outcome.resolved_count == 0
    assert outcome.selection == s


@pytest.mark.parametrize("fault", ["unknown_request", "unknown_candidate", "duplicate", "missing", "free_text", "exception"])
def test_invalid_provider_batch(fault):
    a = synthetic()
    s = select_analysis(a)
    class Resolver:
        def resolve_batch(self, requests):
            r = requests[0]
            valid = FallbackResponse(r.request_id, r.options[0].candidate_id)
            if fault == "exception":
                raise RuntimeError("provider secret")
            return {
                "unknown_request": (replace(valid, request_id="wrong"),),
                "unknown_candidate": (replace(valid, candidate_id="wrong"),),
                "duplicate": (valid, valid),
                "missing": (),
                "free_text": ("arbitrary verbalization",),
            }[fault]
    result = resolve_fallback(a, s, Resolver())
    assert result.status == "provider_or_validation_error"
    assert result.selection == s and result.resolved_count == 0
    assert result.error in ("RuntimeError", "ValueError")


def test_modified_packet_rejected():
    a = synthetic()
    s = select_analysis(a)
    p = plan_fallback(a, s)
    r = p.requests[0]
    modified = replace(r, options=r.options[:-1])
    with pytest.raises(ValueError):
        apply_fallback(a, s, replace(p, requests=(modified,)),
                       [FallbackResponse(r.request_id, "c0")])


@pytest.mark.parametrize("label,primary", [("Час: ", "TIME"), ("Дата: ", None), ("", None)])
def test_not_eligible(label, primary):
    a = synthetic(label, primary)
    assert not plan_fallback(a, select_analysis(a)).requests


def test_option_budget_defers():
    a = synthetic()
    p = plan_fallback(a, select_analysis(a), max_options=2)
    assert p.eligible_count == p.deferred_count == 1
    assert not p.requests


@pytest.mark.parametrize("raw", ["1/0", "31.02.2026", "150 грн 125 коп."])
def test_protected_not_sent(raw):
    a, s = normalize_contextual(raw)
    assert s.text == raw
    assert not plan_fallback(a, s).requests


def test_development_metrics():
    path = Path(__file__).resolve().parents[1] / "scripts" / "evaluate_contextual.py"
    import sys
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location("evaluate_contextual", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    a = synthetic("Час: ")
    s = select_analysis(a)
    record = {"id": "test", "text": a.text, "targets": [{
        "start": len("Час: "), "end": len(a.text), "surface": "2:30",
        "accepted": [{"class": "TIME", "text": "друга година тридцять хвилин"}]}],
        "accepted_outputs": [s.text]}
    metrics = module.summarize([module.evaluate_record(record, a, s)])
    assert metrics["candidate_recall"]["value"] == 1
    assert metrics["selective_accuracy"]["value"] == 1
    assert metrics["preserve_success"]["value"] is None


def test_request_context_tampering_rejected():
    a = synthetic("Тривалість: ")
    s = select_analysis(a)
    p = plan_fallback(a, s)
    r = p.requests[0]
    modified = replace(r, left_context="other")
    with pytest.raises(ValueError):
        apply_fallback(a, s, replace(p, requests=(modified,)),
                       [FallbackResponse(r.request_id, "c0")])


def test_multiple_spans_atomic():
    first = synthetic()
    text = "2:30; 2:30"
    offset = 6
    first_span = first.paths[0].spans[0]
    second_span = replace(first_span, start=offset, end=offset + 4)
    extra = tuple(replace(alt, alternative_id=alt.alternative_id + 3,
                          span=replace(alt.span, start=offset, end=offset + 4))
                  for alt in first.alternatives)
    a = replace(first, text=text,
                paths=(replace(first.paths[0], spans=(first_span, second_span)),),
                alternatives=first.alternatives + extra)
    s = select_analysis(a)
    p = plan_fallback(a, s)
    assert len(p.requests) == 2
    class Resolver:
        def resolve_batch(self, requests):
            return (FallbackResponse(requests[0].request_id, "c0"),
                    FallbackResponse(requests[1].request_id, "invalid"))
    result = resolve_fallback(a, s, Resolver())
    assert result.status == "provider_or_validation_error"
    assert result.selection.text == text and result.resolved_count == 0
    assert plan_fallback(a, s, max_requests=1).deferred_count == 1
