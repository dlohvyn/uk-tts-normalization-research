"""M06C-02a: repeated warm sequential DEV benchmark, isolated per method."""
import argparse
from contextlib import ExitStack
import importlib
import json
import math
from pathlib import Path
import platform
import random
import resource
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter

from compare_core_dev import ROOT, SCOPE, checked_inputs, load, read_rows, sha, write, runtime
from compare_core_dev_ablation import identity_key
from compare_rule_based_dev import REV, PREFIX, extract_package, verify_package_origin

METHODS = ("B0", "B1", "B2", "B3", "H1")


def order(n, repeat, seed=42):
    indices = list(range(n))
    random.Random(seed + repeat).shuffle(indices)
    return indices


def stats(samples):
    if not samples or any(not math.isfinite(x) or x < 0 for x in samples):
        raise ValueError("Invalid timing samples")
    ordered = sorted(samples)
    total = sum(samples)
    if total <= 0:
        raise ValueError("Nonpositive elapsed time")
    return {"samples": len(samples), "median_ms": statistics.median(samples)*1000,
            "p95_ms": ordered[math.ceil(.95*len(ordered))-1]*1000,
            "mean_ms": statistics.mean(samples)*1000, "total_seconds": total,
            "service_records_per_second": len(samples)/total}


def rss_bytes():
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return int(rss)
    if sys.platform.startswith("linux"):
        return int(rss)*1024
    return None


def expected(directory, method, manifest, inputs):
    path = directory / (method + ".predictions.jsonl")
    meta = load(directory / (method + ".run.json"))
    if (meta.get("schema") != "tn-dev-method-run-1" or meta.get("scope") != SCOPE
            or meta.get("method") != method or meta.get("inputs_sha256") != manifest["inputs_sha256"]
            or meta.get("predictions_sha256") != sha(path) or meta.get("records") != len(inputs)):
        raise ValueError("Quality artifact mismatch: " + method)
    rows = read_rows(path)
    if [r["id"] for r in rows] != [r["id"] for r in inputs] or any(
            set(r) != {"id","output"} or not isinstance(r["output"], str) for r in rows):
        raise ValueError("Quality prediction inventory mismatch")
    return meta, [r["output"] for r in rows]


def benchmark_pass(fn, inputs, outputs, indices, sync):
    times = []
    for i in indices:
        sync()
        t = perf_counter()
        result = fn(inputs[i])
        sync()
        times.append(perf_counter()-t)
        if result != outputs[i]:
            raise ValueError("Output drift from saved quality predictions")
    return times


def worker(a, output):
    manifest, inputs = checked_inputs(a.directory)
    meta, outputs = expected(a.directory, a.method, manifest, inputs)
    sync = lambda: None
    actual_device = "cpu"
    torch_info = {}
    engine = None
    with ExitStack() as stack:
        if a.method == "H1":
            import torch
            actual_device = a.device
            if actual_device == "auto":
                actual_device = ("cuda" if torch.cuda.is_available()
                                 else "mps" if torch.backends.mps.is_available() else "cpu")
            if actual_device == "cuda":
                sync = torch.cuda.synchronize
            elif actual_device == "mps":
                sync = torch.mps.synchronize
            torch_info = {"version": str(torch.__version__), "threads": torch.get_num_threads(),
                          "interop_threads": torch.get_num_interop_threads()}
        t = perf_counter()
        if a.method == "B0":
            if meta["config"] != {"mode":"identity"}:
                raise ValueError("Identity config mismatch")
            fn = lambda row: row["text"]
        elif a.method == "B1":
            raw = subprocess.check_output(["git", "-C", str(a.dissertation_root), "archive",
                                           "--format=tar", REV, PREFIX])
            root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="m06c-b1-"))).resolve()
            hashes = extract_package(raw, root)
            if (meta["identity"]["revision"] != REV
                    or hashes != meta["identity"]["package_files_sha256"]
                    or meta["identity"]["python"] != platform.python_version()):
                raise ValueError("B1 package/environment mismatch")
            expected_config = {"factory":"core_normalizer","punctuation_policy":"preserve_terminal",
                               "locale":"record format_locale or uk-UA","latin_names":"en-GB",
                               "symbol_mode":"READ_SYMBOL","external_morphology":False,"caller_locks":False}
            if meta["config"] != expected_config:
                raise ValueError("B1 quality config mismatch")
            if any(n == "rule_based" or n.startswith("rule_based.") for n in sys.modules):
                raise ValueError("Rule package already imported")
            sys.path.insert(0, str(root))
            stack.callback(sys.path.pop, 0)
            package = importlib.import_module("rule_based")
            verify_package_origin(package, root)
            engines = {}
            def fn(row):
                locale = row["format_locale"] or "uk-UA"
                if locale not in engines:
                    engines[locale] = package.core_normalizer(locale=locale, punctuation_policy="preserve_terminal")
                return engines[locale].normalize(row["text"]).text
        else:
            engine, identity, config = runtime(a.method, a.cache_dir, a.device, a.semantic_head)
            if identity_key(identity) != identity_key(meta["identity"]) or config != meta["config"]:
                raise ValueError("Runtime/config mismatch with quality run")
            fn = lambda row: engine.normalize(row["text"], format_locale=row["format_locale"]).text
        setup = perf_counter()-t
        first = benchmark_pass(fn, inputs, outputs, order(len(inputs), 0), sync)
        warm = []
        for r in range(1, a.repeats+1):
            warm.append(benchmark_pass(fn, inputs, outputs, order(len(inputs), r), sync))
        providers = getattr(engine, "providers", None)
        provenance = getattr(engine, "provenance", None)
        provider_metadata = getattr(providers, "metadata", {})
        if a.method == "H1":
            for k in ("mlm", "encoder"):
                if k in provider_metadata and provider_metadata[k].get("device") != actual_device:
                    raise ValueError("Unexpected actual neural device")
        report = {"method":a.method,"records":len(inputs),"repeats":a.repeats,
                  "input_manifest_sha256":sha(a.directory/"manifest.json"),
                  "quality_run_sha256":sha(a.directory/(a.method+".run.json")),
                  "setup_seconds_including_preflight":setup,
                  "first_pass":stats(first),"warm":stats([x for group in warm for x in group]),
                  "warm_pass_seconds":[sum(x) for x in warm],"peak_process_rss_bytes":rss_bytes(),
                  "output_matches_quality":True,"device":actual_device,"torch":torch_info,
                  "python":platform.python_version(),"platform":platform.platform(),
                  "providers":provider_metadata,
                  "provider_prepare_seconds":getattr(providers,"prepare_seconds",{}),
                  "provenance_cache":provenance.stats() if provenance is not None else None}
        write(output,report)
        print(json.dumps({"method":a.method,"warm":report["warm"],
                          "first_pass_seconds":report["first_pass"]["total_seconds"],
                          "setup_seconds":setup,"peak_process_rss_bytes":report["peak_process_rss_bytes"],
                          "device":actual_device,"output_matches_quality":True},sort_keys=True),flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=ROOT/"outputs/m06b-dev-calibration-v1")
    p.add_argument("--dissertation-root",type=Path,required=True)
    p.add_argument("--cache-dir",type=Path,default=ROOT/".cache/strict")
    p.add_argument("--semantic-head",type=Path,default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--method",choices=METHODS,help=argparse.SUPPRESS)
    p.add_argument("--worker-output",type=Path,help=argparse.SUPPRESS)
    a = p.parse_args()
    a.directory = a.directory.resolve()
    if not a.directory.is_relative_to((ROOT/"outputs").resolve()) or not 1<=a.repeats<=10:
        p.error("Use DEV output directory and 1..10 repetitions")
    if a.method:
        if not a.worker_output or a.worker_output.resolve().parent != a.directory:
            p.error("Invalid worker output")
        worker(a,a.worker_output)
        return
    if a.worker_output:
        p.error("Unexpected worker output")
    checked_inputs(a.directory)
    index=1
    while any(a.directory.glob(f"performance-{index:02d}*")):
        index+=1
    prefix=f"performance-{index:02d}"
    reports={}
    for method in METHODS:
        path=a.directory/(prefix+"-"+method+".json")
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--directory",str(a.directory),
                        "--dissertation-root",str(a.dissertation_root),"--cache-dir",str(a.cache_dir),
                        "--semantic-head",str(a.semantic_head),"--device",a.device,"--repeats",str(a.repeats),
                        "--method",method,"--worker-output",str(path)],check=True)
        reports[method]=load(path)
    summary={"status":"DEV_PERFORMANCE_SCORED","scope":SCOPE,
             "method_order":METHODS,"records":185,"repeats":a.repeats,"seed":42,
             "policy":"One fresh process per method; existing disk cache; first full pass warms lazy resources; seeded common input order per pass; sequential warm service latency with device synchronization; no I/O in timed call except runtime-internal loading.",
             "limitations":["Setup includes identity verification or extraction; not comparable pure load time.",
                            "First-pass time is not an empty-cache cold-start benchmark.",
                            "Repeated same inputs; no unseen-surface or concurrency benchmark.",
                            "RSS is peak whole-process host memory including imports, setup and all passes; not GPU memory.",
                            "Fixed method order and single process replicate per method; machine load can confound timings.",
                            "DEV only; no production SLA."],
             "results":reports}
    write(a.directory/(prefix+".json"),summary)
    print(json.dumps({"status":summary["status"],"records":185,"repeats":a.repeats,
                      "results":{k:{f:v[f] for f in ("warm","first_pass","setup_seconds_including_preflight",
                                   "peak_process_rss_bytes","device","output_matches_quality")}
                                 for k,v in reports.items()}},sort_keys=True))


if __name__=="__main__":
    main()
