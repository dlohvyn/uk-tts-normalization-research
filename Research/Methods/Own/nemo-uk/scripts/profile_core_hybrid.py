"""OPT-01: observational profiling of frozen H1 on the common DEV CAL bundle."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager
from functools import wraps
import json
import math
from pathlib import Path
import platform
from time import perf_counter
from unittest.mock import patch

from compare_core_dev import ROOT, SCOPE, checked_inputs, runtime, sha, write
from compare_core_dev_ablation import identity_key
from benchmark_core_dev_comparison import expected, order, rss_bytes, stats

BASE = "b52deed03c1212c6618ceddf617e1df1f62b2f49"


class Timings:
    """Single-thread nested timer. Exclusive times never double-count children."""
    def __init__(self, clock=perf_counter):
        self.clock = clock
        self.stack = []
        self.rows = defaultdict(lambda: {"calls": 0, "errors": 0,
                                         "inclusive_seconds": 0., "exclusive_seconds": 0.})

    @contextmanager
    def measure(self, name):
        frame = [self.clock(), 0.]
        self.stack.append(frame)
        row = self.rows[name]
        row["calls"] += 1
        try:
            yield
        except BaseException:
            row["errors"] += 1
            raise
        finally:
            elapsed = self.clock() - frame[0]
            self.stack.pop()
            row["inclusive_seconds"] += elapsed
            row["exclusive_seconds"] += max(0., elapsed - frame[1])
            if self.stack:
                self.stack[-1][1] += elapsed

    def wrap(self, fn, name):
        @wraps(fn)
        def call(*args, **kwargs):
            label = name(*args, **kwargs) if callable(name) else name
            with self.measure(label):
                return fn(*args, **kwargs)
        return call

    def reset(self):
        if self.stack:
            raise ValueError("Unbalanced timing stack")
        self.rows.clear()

    def snapshot(self):
        if self.stack:
            raise ValueError("Unbalanced timing stack")
        return {k: dict(v) for k, v in self.rows.items()}


@contextmanager
def instrument(timer):
    """Patch exact call-site aliases in this process only; restore on exit."""
    from uk_tn_runtime import runtime as rt, selector, numeric_context, lexical_context
    from uk_tn_runtime import temporal_realization, quantity_realization, compound_composition
    from uk_tn_runtime import encoder, mlm, morphology, feature_graphs
    from nemo_text_processing.text_normalization.uk import contextual_selection as cs
    from nemo_text_processing.text_normalization.uk import hypothesis_analysis as ha
    from nemo_text_processing.text_normalization.uk import class_routed as cr

    # The runtime imports some functions by value, others inside normalize().
    # Patch the bound aliases, not just their original definitions.
    targets = [
        (rt, "validate_locks", "protection.validate_locks"),
        (rt, "detect_structural", "protection.structural"),
        (rt, "verify_protected_selection", "protection.verify"),
        (cs, "analyze_sentence", "wfst.analysis"),
        (ha, "analyze_sentence", "wfst.analysis"),
        (ha, "_path_candidates", "wfst.classification_paths"),
        (ha, "_token_lattice", "wfst.token_lattice"),
        (ha, "probe_span", "wfst.span_probe"),
        (cr, "_token_lattice", "wfst.token_lattice"),
        (rt, "select_analysis", "selection.contextual"),
        (cs, "select_analysis", "selection.contextual"),
        (cs.RuleSelector, "choose", "selection.rule"),
        (selector.HybridSelector, "choose", "selection.hybrid"),
        (selector, "candidate_groups", "selection.candidate_groups"),
        (selector, "filter_choices", "selection.morphology_filter"),
        (selector, "predict_features", "selection.morphology_features"),
        (selector, "evidence_decision", "selection.evidence"),
        (selector, "lexical_integer_evidence", "selection.integer_lexical"),
        (selector, "syntactic_integer_evidence", "selection.integer_syntactic"),
        (rt.LocalProviders, "semantic", "provider.semantic"),
        (rt.LocalProviders, "parse", "provider.parse"),
        (rt.LocalProviders, "score", "provider.pll"),
        (rt.LocalProviders, "_load_mlm", "provider.mlm_access"),
        (rt.LocalProviders, "_load_encoder", "provider.encoder_access"),
        (encoder.Encoder, "encode", "neural.encoder"),
        (mlm.LocalMLM, "score", "neural.mlm_score"),
        (morphology.SpacyAdapter, "parse", "neural.spacy_parse"),
        (rt.ProvenanceCache, "get", "cache.provenance"),
        (feature_graphs.FeatureGraphs, "__call__", "cache.feature_graphs"),
        (numeric_context, "proposals", "realization.numeric_proposals"),
        (numeric_context.NumericSelector, "choose", "selection.numeric"),
        (temporal_realization, "realize_selection",
         lambda *a, **kw: "realization.quantity" if kw.get("decision_reason") ==
         "quantity_context_realization" else "realization.temporal"),
        (compound_composition, "compose_selection", "realization.compound"),
        (lexical_context, "refine", "realization.lexical"),
    ]
    for module in (cs, temporal_realization, compound_composition, lexical_context):
        targets.append((module, "reconstruct", "reconstruction"))
    for module in (temporal_realization, compound_composition, lexical_context):
        targets.append((module, "verify_protected_selection", "protection.verify"))
    with ExitStack() as stack:
        for obj, attr, label in targets:
            fn = getattr(obj, attr)  # fail closed if the frozen interface changes
            stack.enter_context(patch.object(obj, attr, timer.wrap(fn, label)))
        yield


def counters(engine):
    p = engine.providers
    c = engine.provenance
    m = p.mlm
    return {"actual_mlm_masked_rows": getattr(m, "masked_rows", 0),
            "actual_mlm_forward_batches": getattr(m, "forward_batches", 0),
            "provenance_hits": c.hits, "provenance_misses": c.misses,
            "provenance_failures": c.failures, "provenance_build_seconds": c.build_seconds}


def delta(before, after):
    result = {k: after[k]-v for k, v in before.items()}
    if any(v < 0 for v in result.values()):
        raise ValueError("Runtime counter decreased")
    return result


def workload(result, timing, counts):
    raw = result.initial_analysis or result.analysis
    final = result.analysis
    if raw is None or final is None:
        raise ValueError("Missing analysis diagnostics")
    trace = result.trace
    calls = lambda name: timing.get(name, {}).get("calls", 0)
    primary = next(p for p in raw.paths if p.primary)
    return {**counts, "primary_spans": len(primary.spans),
            "raw_paths": len(raw.paths), "raw_alternatives": len(raw.alternatives),
            "raw_candidate_occurrences": sum(len(a.candidates) for a in raw.alternatives),
            "final_alternatives": len(final.alternatives),
            "final_candidate_occurrences": sum(len(a.candidates) for a in final.alternatives),
            "probes_attempted": raw.probes_attempted,
            "path_limit_reached": int(raw.path_limit_reached),
            "probe_limit_reached": int(raw.probe_limit_reached),
            "trace_spans": len(trace),
            "original_group_candidates": sum(len(t.get("original_candidates", ())) for t in trace),
            "retained_group_candidates": sum(len(t.get("retained_candidates", ())) for t in trace),
            "logical_masked_rows": sum(t.get("masked_rows", 0) for t in trace),
            "semantic_provider_calls": calls("provider.semantic"),
            "parser_provider_calls": calls("provider.parse"),
            "pll_provider_calls": calls("provider.pll"),
            "encoder_calls": calls("neural.encoder"),
            "provider_error_spans": sum(t.get("reason") == "hybrid_provider_error" for t in trace),
            "singleton_spans": sum(t.get("reason") == "hybrid_singleton" for t in trace),
            "temporal_realizations": len(result.temporal_realizations),
            "quantity_realizations": len(result.quantity_realizations),
            "compound_compositions": len(result.compound_compositions),
            "numeric_resolutions": len(result.numeric_resolutions),
            "lexical_resolutions": len(result.lexical_resolutions),
            "semantic_sources": dict(Counter(t.get("semantic_source", "not_reached") for t in trace)),
            "selection_reasons": dict(Counter(t.get("reason", "not_recorded") for t in trace))}


def summarize(records):
    if not records:
        raise ValueError("No profiled records")
    totals = defaultdict(lambda: Counter())
    work = Counter()
    sources, reasons = Counter(), Counter()
    for row in records:
        for name, value in row["stages"].items():
            totals[name].update(value)
        for k, v in row["workload"].items():
            if k == "semantic_sources":
                sources.update(v)
            elif k == "selection_reasons":
                reasons.update(v)
            else:
                work[k] += v
    total = sum(r["seconds"] for r in records)
    stages = {k: dict(v) | {"exclusive_share": v["exclusive_seconds"]/total}
              for k, v in sorted(totals.items(), key=lambda item: -item[1]["exclusive_seconds"])}
    accounted = sum(v["exclusive_seconds"] for v in stages.values())
    # Outer synchronization, wrapper overhead, and uninstrumented code are residual.
    if accounted > total + 1e-6:
        raise ValueError("Exclusive time accounting exceeds wall time")
    strata = {}
    for label, predicate in (
            ("no_neural_provider", lambda w: not (w["semantic_provider_calls"] or w["pll_provider_calls"] or w["parser_provider_calls"])),
            ("parser_only", lambda w: w["parser_provider_calls"] and not (w["semantic_provider_calls"] or w["pll_provider_calls"])),
            ("encoder_without_pll", lambda w: w["semantic_provider_calls"] and not w["pll_provider_calls"]),
            ("pll", lambda w: w["pll_provider_calls"])):
        subset = [r["seconds"] for r in records if predicate(r["workload"])]
        strata[label] = {"records": len(subset), "latency": stats(subset) if subset else None}
    return {"latency": stats([r["seconds"] for r in records]), "stage_totals": stages,
            "unattributed_seconds": max(0., total-accounted),
            "workload": dict(work), "semantic_sources": dict(sources),
            "selection_reasons": dict(reasons), "routing_strata": strata}


def memory(torch, device):
    report = {"peak_host_rss_bytes": rss_bytes()}
    if device == "mps":
        report.update(mps_current_allocated_bytes=torch.mps.current_allocated_memory(),
                      mps_driver_allocated_bytes=torch.mps.driver_allocated_memory())
    elif device == "cuda":
        report.update(cuda_current_allocated_bytes=torch.cuda.memory_allocated(),
                      cuda_peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                      cuda_current_reserved_bytes=torch.cuda.memory_reserved())
    return report


def measured_pass(engine, inputs, outputs, indices, sync, timer, profiled):
    records = []
    for i in indices:
        row = inputs[i]
        before = counters(engine)
        timer.reset()
        sync()
        start = perf_counter()
        result = engine.normalize(row["text"], format_locale=row["format_locale"],
                                  include_analysis=True)
        sync()
        seconds = perf_counter()-start
        if result.text != outputs[i]:
            raise ValueError("H1 output drift from frozen quality prediction")
        timing = timer.snapshot()
        record = {"id": row["id"], "seconds": seconds, "locale": row["format_locale"],
                  "input_chars": len(row["text"])}
        if profiled:
            record.update(stages=timing,
                          workload=workload(result, timing, delta(before, counters(engine))))
        records.append(record)
    return records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory", type=Path, default=ROOT/"outputs/m06b-dev-calibration-v1")
    p.add_argument("--cache-dir", type=Path, default=ROOT/".cache/strict")
    p.add_argument("--semantic-head", type=Path, default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--device", choices=("auto","cpu","mps","cuda"), default="auto")
    p.add_argument("--repeats", type=int, default=2)
    a = p.parse_args()
    a.directory = a.directory.resolve()
    if not a.directory.is_relative_to((ROOT/"outputs").resolve()) or not 1 <= a.repeats <= 5:
        p.error("Use repository DEV output directory and 1..5 repeats")
    manifest, inputs = checked_inputs(a.directory)
    meta, outputs = expected(a.directory, "H1", manifest, inputs)
    import torch
    device = a.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    sync = torch.cuda.synchronize if device == "cuda" else torch.mps.synchronize if device == "mps" else lambda: None
    start = perf_counter()
    engine, identity, config = runtime("H1", a.cache_dir, a.device, a.semantic_head)
    setup = perf_counter()-start
    if identity_key(identity) != identity_key(meta["identity"]) or config != meta["config"]:
        raise ValueError("Frozen H1 runtime/config mismatch")
    timer = Timings()
    memory_samples = {"after_setup": memory(torch,device)}
    with instrument(timer):
        first = measured_pass(engine, inputs, outputs, order(len(inputs),0), sync,timer,True)
        memory_samples["after_first_pass"] = memory(torch,device)
        warm = []
        for i in range(1,a.repeats+1):
            warm.extend(measured_pass(engine,inputs,outputs,order(len(inputs),i),sync,timer,True))
            memory_samples["after_profiled_pass_"+str(i)] = memory(torch,device)
    control = measured_pass(engine,inputs,outputs,order(len(inputs),1),sync,timer,False)
    memory_samples["after_control"] = memory(torch,device)
    for name in ("mlm","encoder"):
        if name in engine.providers.metadata and engine.providers.metadata[name].get("device") != device:
            raise ValueError("Unexpected actual provider device")
    first_summary, warm_summary = summarize(first), summarize(warm)
    control_summary = stats([r["seconds"] for r in control])
    index=1
    while (a.directory/f"opt01-profile-{index:02d}.json").exists():
        index += 1
    output = a.directory/f"opt01-profile-{index:02d}.json"
    report = {"status":"OPT01_DEV_PROFILED", "scope":SCOPE, "frozen_base":BASE,
              "input_manifest_sha256":sha(a.directory/"manifest.json"),
              "quality_run_sha256":sha(a.directory/"H1.run.json"),
              "identity":identity,"config":config,"device":device,
              "hardware":{"platform":platform.platform(),"processor":platform.processor(),
                          "torch":str(torch.__version__),"threads":torch.get_num_threads()},
              "setup_seconds_including_preflight":setup,"records":len(inputs),"repeats":a.repeats,
              "output_matches_quality":True,"first_pass":first_summary,"warm":warm_summary,
              "uninstrumented_warm_control":control_summary,
              "memory_snapshots":memory_samples,
              "provider_metadata":engine.providers.metadata,
              "provider_prepare_seconds":engine.providers.prepare_seconds,
              "final_provenance_cache":engine.provenance.stats(),
              "per_record_first":first,"per_record_warm":warm,"per_record_control":control,
              "limitations":["Nested exclusive host wall time, not accelerator kernel timings.",
                             "Synchronize only request boundaries; async work may be attributed to a later stage.",
                             "Instrumentation overhead and cache order affect timings; control is descriptive, not correction factor.",
                             "Candidate counts are occurrences, not distinct semantic readings.",
                             "MLM physical counters count completed batches/rows; errors can leave partial work.",
                             "MPS memory snapshots are not peaks; host RSS is process high-water mark.",
                             "Repeated DEV inputs, existing disk caches; no TEST or production claim."]}
    write(output,report)
    print(json.dumps({"status":report["status"],"records":len(inputs),"repeats":a.repeats,
                      "device":device,"output_matches_quality":True,
                      "warm_latency":warm_summary["latency"],
                      "stage_exclusive_ms":{k:round(v["exclusive_seconds"]*1000,3)
                                            for k,v in warm_summary["stage_totals"].items()},
                      "stage_calls":{k:v["calls"] for k,v in warm_summary["stage_totals"].items()},
                      "unattributed_ms":round(warm_summary["unattributed_seconds"]*1000,3),
                      "workload":warm_summary["workload"],"semantic_sources":warm_summary["semantic_sources"],
                      "selection_reasons":warm_summary["selection_reasons"],
                      "routing_strata":warm_summary["routing_strata"],
                      "control_latency":control_summary,"memory_snapshots":memory_samples,
                      "provider_prepare_seconds":report["provider_prepare_seconds"],
                      "final_provenance_cache":report["final_provenance_cache"],
                      "report":str(output)},sort_keys=True,allow_nan=False))


if __name__ == "__main__":
    main()
