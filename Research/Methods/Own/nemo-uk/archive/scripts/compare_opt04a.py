"""OPT-04A: isolated H1/H2a numerical, decision and performance comparison."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

# Shared tools remain in the active repository.
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts"))
from compare_core_dev import ROOT, SCOPE, checked_inputs, runtime, sha, write, load
from compare_core_dev_ablation import identity_key
from benchmark_core_dev_comparison import expected, order, stats
from profile_core_hybrid import memory
from opt04a_projection import provider_type, verify_architecture

from comparison_metrics import ABS_TOL, compare_records, decision_digest, digest

VARIANTS = ("H1", "H2a")


def validate(engine, inputs, outputs, sync):
    provider = engine.providers
    original = provider.score
    records = []
    captured = []

    def observed(text, start, end):
        key = digest([text, start, end])
        try:
            result = original(text, start, end)
        except (ValueError, RuntimeError) as exc:
            captured.append({"key": key, "error": type(exc).__name__})
            raise
        captured.append({"key": key, **asdict(result)})
        return result

    provider.score = observed
    try:
        for row, expected_output in zip(inputs, outputs, strict=True):
            captured.clear()
            sync()
            result = engine.normalize(row["text"], format_locale=row["format_locale"])
            sync()
            records.append({"id": row["id"], "output_sha256": digest(result.text),
                            "decision_sha256": decision_digest(result),
                            "matches_frozen_h1": result.text == expected_output,
                            "scores": list(captured)})
    finally:
        del provider.score
    return records


def worker(a):
    manifest, inputs = checked_inputs(a.directory)
    meta, outputs = expected(a.directory, "H1", manifest, inputs)
    import torch
    device = a.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    sync = torch.cuda.synchronize if device == "cuda" else torch.mps.synchronize if device == "mps" else lambda: None
    engine, identity, config = runtime("H1", a.cache_dir, a.device, a.semantic_head)
    if identity_key(identity) != identity_key(meta["identity"]) or config != meta["config"]:
        raise ValueError("Frozen H1 identity/config mismatch")
    if a.variant == "H2a":
        engine.providers = provider_type()(engine.config)
    # Explicitly validate the model outside the selector's abstention handler.
    # Both workers load the same checkpoint before any timed pass.
    start = perf_counter()
    model = engine.providers._load_mlm()
    verify_architecture(model.model)
    sync()
    load_seconds = perf_counter()-start
    initial_memory = memory(torch, device)
    validation = validate(engine, inputs, outputs, sync)
    if a.variant == "H1" and not all(r["matches_frozen_h1"] for r in validation):
        raise ValueError("Baseline output drift")
    expected_hashes = [r["output_sha256"] for r in validation]
    after_validation = memory(torch, device)
    counters_before = (model.masked_rows, model.forward_batches)
    proj_before = model.projection_stats() if a.variant == "H2a" else {}
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    times, pll_times = [], []
    # Validation is the initial full warm-up; time unwrapped production calls.
    # No per-call projection synchronization beyond original scorer behavior.
    for repeat in range(1, a.repeats+1):
        for i in order(len(inputs), repeat):
            row = inputs[i]
            prior = model.forward_batches
            sync()
            t = perf_counter()
            result = engine.normalize(row["text"], format_locale=row["format_locale"])
            sync()
            elapsed = perf_counter()-t
            times.append(elapsed)
            if model.forward_batches > prior:
                pll_times.append(elapsed)
            if digest(result.text) != expected_hashes[i]:
                raise ValueError("Output drift within benchmark variant")
    projection = {}
    if proj_before:
        projection = {k: v-proj_before[k] for k,v in model.projection_stats().items()}
    report = {"variant":a.variant,"scope":SCOPE,"records":len(inputs),"repeats":a.repeats,
              "device":device,"identity":identity,"config":config,
              "input_manifest_sha256":sha(a.directory/"manifest.json"),
              "quality_run_sha256":sha(a.directory/"H1.run.json"),
              "experiment_sha256":sha(Path(__file__).resolve()),
              "provider_sha256":sha(Path(__file__).with_name("opt04a_projection.py")),
              "model_load_seconds":load_seconds,
              "warm_latency":stats(times),"pll_request_latency":stats(pll_times) if pll_times else None,
              "masked_rows":model.masked_rows-counters_before[0],
              "forward_batches":model.forward_batches-counters_before[1],
              "projection_workload":projection,
              "memory":{"after_model_load":initial_memory,"after_validation":after_validation,
                        "after_warm":memory(torch,device)},
              "validation":validation}
    write(a.worker_output, report)
    print(json.dumps({"variant":a.variant,"warm_latency":report["warm_latency"],
                      "pll_request_latency":report["pll_request_latency"],
                      "masked_rows":report["masked_rows"],"forward_batches":report["forward_batches"],
                      "projection_workload":projection,"memory":report["memory"]},sort_keys=True),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=ROOT/"outputs/m06b-dev-calibration-v1")
    p.add_argument("--cache-dir",type=Path,default=ROOT/".cache/strict")
    p.add_argument("--semantic-head",type=Path,default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--reverse",action="store_true")
    p.add_argument("--variant",choices=VARIANTS,help=argparse.SUPPRESS)
    p.add_argument("--worker-output",type=Path,help=argparse.SUPPRESS)
    a=p.parse_args()
    a.directory=a.directory.resolve()
    if not a.directory.is_relative_to((ROOT/"outputs").resolve()) or not 1<=a.repeats<=10:
        p.error("Use repository DEV output directory and 1..10 repeats")
    if a.variant:
        if not a.worker_output or a.worker_output.resolve().parent != a.directory:
            p.error("Invalid worker output")
        worker(a)
        return
    if a.worker_output:
        p.error("Unexpected worker output")
    checked_inputs(a.directory)
    index=1
    while any(a.directory.glob(f"opt04a-{index:02d}*")):
        index+=1
    prefix=f"opt04a-{index:02d}"
    reports={}
    sequence=tuple(reversed(VARIANTS)) if a.reverse else VARIANTS
    for variant in sequence:
        path=a.directory/(prefix+"-"+variant+".json")
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--directory",str(a.directory),
                        "--cache-dir",str(a.cache_dir),"--semantic-head",str(a.semantic_head),
                        "--device",a.device,"--repeats",str(a.repeats),"--variant",variant,
                        "--worker-output",str(path)],check=True)
        reports[variant]=load(path)
    h1,h2=(reports[v] for v in VARIANTS)
    for key in ("identity","config","device","input_manifest_sha256","quality_run_sha256",
                "experiment_sha256","provider_sha256","repeats"):
        if h1[key]!=h2[key]:
            raise ValueError("Worker mismatch: "+key)
    checks=compare_records(h1["validation"],h2["validation"])
    checks["frozen_output_matches"]=sum(r["matches_frozen_h1"] for r in h2["validation"])
    checks["workload_equal"]=all(h1[k]==h2[k] for k in ("masked_rows","forward_batches"))
    checks["passed"] &= checks["frozen_output_matches"]==185 and checks["workload_equal"]
    result={"status":"OPT04A_DEV_EQUIVALENT" if checks["passed"] else "OPT04A_DEV_REJECTED",
            "scope":SCOPE,"records":185,"repeats":a.repeats,"device":h1["device"],
            "absolute_score_tolerance":ABS_TOL,"checks":checks,"order":sequence,
            "reports":{v:{k:x for k,x in r.items() if k!="validation"} for v,r in reports.items()},
            "limitations":["Calibration-only equivalence, no independent TEST.",
                           "One fresh process per variant, fixed order unless reversed.",
                           "MPS memory snapshots not peak GPU memory; logical projection sizes are not RSS savings.",
                           "Warm repeated-input workload; no cross-candidate batching or routing change."]}
    output=a.directory/(prefix+".json")
    write(output,result)
    print(json.dumps({"status":result["status"],"device":result["device"],"checks":checks,
                      "absolute_score_tolerance":ABS_TOL,"report":str(output)},sort_keys=True))
    if not checks["passed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
