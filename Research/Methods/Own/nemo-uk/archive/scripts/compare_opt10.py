"""OPT-10: controlled cumulative comparison of H1, H2d and H2e, CAL only."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import statistics
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

# Shared tools remain in the active repository.
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts"))
from compare_core_dev import ROOT, SCOPE, checked_inputs, runtime, sha, write, load
from compare_core_dev_ablation import identity_key
from benchmark_core_dev_comparison import expected, order, stats
from comparison_metrics import compare_records, ABS_TOL
from compare_opt04b import validation_pass
from opt04a_projection import provider_type, verify_architecture
from opt03a_probe_cache import ProbeCache
from opt03b_path_reuse import shared_paths
from opt05a_encoder import encoder_type
from opt04b_batching import Batcher, selector_type
from profile_core_hybrid import memory

VARIANTS = ("H1", "H2d", "H2e")
CAPACITY = 128
FILES = ("compare_opt10.py","compare_opt04b.py","compare_opt04a.py",
         "opt04a_projection.py","opt03a_probe_cache.py","opt03b_path_reuse.py",
         "opt05a_encoder.py","opt04b_batching.py")


def block_order(block):
    i=block%len(VARIANTS)
    return VARIANTS[i:]+VARIANTS[:i]


def track(engine, model, cache, inputs, outputs, sync, repeats, empty):
    times, pll_times = [], []
    cache_before=cache.stats() if cache is not None else None
    before=(model.masked_rows, model.forward_batches)
    for repeat in range(1,repeats+1):
        if empty and cache is not None:
            cache.clear_entries()
        for i in order(len(inputs),repeat):
            row=inputs[i]
            batches=model.forward_batches
            sync()
            t=perf_counter()
            result=engine.normalize(row["text"],format_locale=row["format_locale"])
            sync()
            elapsed=perf_counter()-t
            times.append(elapsed)
            if model.forward_batches>batches:
                pll_times.append(elapsed)
            if result.text!=outputs[i]:
                raise ValueError("Timed output drift from frozen H1")
    cache_delta=None
    if cache is not None:
        after=cache.stats()
        cache_delta={k:after[k]-cache_before[k] for k in
                     ("hits","misses","evictions","failures","probe_seconds")}
    return {"latency":stats(times),"pll_request_latency":stats(pll_times) if pll_times else None,
            "masked_rows":model.masked_rows-before[0],
            "forward_batches":model.forward_batches-before[1],"cache_delta":cache_delta}


def worker(a):
    import torch
    from nemo_text_processing.text_normalization.uk import hypothesis_analysis as ha
    from uk_tn_runtime import runtime as rt
    manifest,inputs=checked_inputs(a.directory)
    meta,outputs=expected(a.directory,"H1",manifest,inputs)
    engine,identity,config=runtime("H1",a.cache_dir,a.device,a.semantic_head)
    if identity_key(identity)!=identity_key(meta["identity"]) or config!=meta["config"]:
        raise ValueError("Frozen H1 identity/config mismatch")
    optimized=a.variant!="H1"
    if optimized:
        engine.providers=provider_type()(engine.config)
    start=perf_counter()
    model=engine.providers._load_mlm()
    verify_architecture(model.model)
    device=model.device
    sync=torch.cuda.synchronize if device=="cuda" else torch.mps.synchronize if device=="mps" else lambda:None
    sync()
    load_seconds=perf_counter()-start
    snapshots={"model_loaded":memory(torch,device)}
    cache=ProbeCache(ha.probe_span,CAPACITY) if optimized else None
    batcher=Batcher(model,enabled=a.variant=="H2e")
    selector=selector_type(batcher)
    Encoder,sentence_only=encoder_type()
    with ExitStack() as stack:
        if optimized:
            stack.enter_context(patch.object(ha,"probe_span",cache))
            stack.enter_context(patch.object(ha,"_path_candidates",shared_paths))
            stack.enter_context(patch.object(Encoder,"encode",sentence_only))
        if a.variant=="H2e":
            stack.enter_context(patch.object(rt,"HybridSelector",selector))
        # Capture the same logical score inventory in all variants.
        # No diagnostic selector wrapper in timed H1/H2d requests.
        with patch.object(rt,"HybridSelector",selector):
            validation=validation_pass(engine,inputs,outputs,sync,batcher)
        snapshots["after_validation"]=memory(torch,device)
        batch_before=batcher.stats()
        warm=track(engine,model,cache,inputs,outputs,sync,a.repeats,False)
        snapshots["after_warm"]=memory(torch,device)
        empty=track(engine,model,cache,inputs,outputs,sync,a.repeats,True)
        snapshots["after_empty_surface_cache"]=memory(torch,device)
        batch_after=batcher.stats()
        batch_delta={k:batch_after[k]-batch_before[k] for k in batch_after}
        with patch.object(rt,"HybridSelector",selector):
            again=validation_pass(engine,inputs,outputs,sync,batcher)
        if again!=validation:
            raise ValueError("Within-process analysis or score drift")
    report={"variant":a.variant,"scope":SCOPE,"records":len(inputs),"repeats":a.repeats,
            "device":device,"identity":identity,"config":config,
            "manifest_sha256":sha(a.directory/"manifest.json"),
            "quality_run_sha256":sha(a.directory/"H1.run.json"),
            "sources":{**{f:sha(Path(__file__).with_name(f)) for f in FILES},
                       "comparison_metrics.py":sha(ROOT / "scripts/comparison_metrics.py")},
            "validation":validation,"warm":warm,"empty_surface_cache":empty,
            "batch_delta":batch_delta,"memory":snapshots,"model_load_seconds":load_seconds}
    write(a.worker_output,report)
    print(json.dumps({"variant":a.variant,"warm":warm,"empty_surface_cache":empty,
                      "peak_host_rss_bytes":snapshots["after_empty_surface_cache"]["peak_host_rss_bytes"],
                      "batch_delta":batch_delta},sort_keys=True),flush=True)


def gate(base,other):
    for k in ("identity","config","device","manifest_sha256","quality_run_sha256","sources","records","repeats"):
        if base[k]!=other[k]:
            raise ValueError("Worker identity mismatch: "+k)
    aa,bb=base["validation"],other["validation"]
    if len(aa)!=185 or [r["id"] for r in aa]!=[r["id"] for r in bb]:
        raise ValueError("Validation inventory mismatch")
    checks=compare_records(aa,bb)
    extra={k:sum(a[k]!=b[k] for a,b in zip(aa,bb,strict=True))
           for k in ("initial_analysis","final_analysis","semantic_scores","semantic_calls")}
    same_rows=all(base[k]["masked_rows"]==other[k]["masked_rows"]
                  for k in ("warm","empty_surface_cache"))
    batch_saved=sum(base[k]["forward_batches"]-other[k]["forward_batches"]
                    for k in ("warm","empty_surface_cache"))
    bd=other["batch_delta"]
    batches_match=batch_saved==bd["sequential_batches"]-bd["packed_batches"]
    return {"passed":checks["passed"] and not any(extra.values()) and same_rows
            and batches_match and bd["fallbacks"]==0,
            "score_checks":checks,"analysis_semantic_mismatches":extra,
            "same_masked_rows":same_rows,"batch_count_matches":batches_match,
            "forward_batches_saved":batch_saved,"fallbacks":bd["fallbacks"]}


def aggregate(blocks):
    result={}
    for v in VARIANTS:
        rows=[b["reports"][v] for b in blocks]
        result[v]={}
        for track_name in ("warm","empty_surface_cache"):
            # Equal-weight per-process statistics, not pooled pseudo-replicates.
            result[v][track_name]={k:statistics.median(r[track_name]["latency"][k] for r in rows)
                                  for k in ("mean_ms","median_ms","p95_ms","service_records_per_second")}
            result[v][track_name]["process_mean_ms"]=[r[track_name]["latency"]["mean_ms"] for r in rows]
        result[v]["peak_host_rss_bytes_median"]=statistics.median(
            r["memory"]["after_empty_surface_cache"]["peak_host_rss_bytes"] for r in rows)
        result[v]["peak_host_rss_bytes_by_process"]=[
            r["memory"]["after_empty_surface_cache"]["peak_host_rss_bytes"] for r in rows]
    paired={}
    for base,candidate in (("H1","H2d"),("H1","H2e"),("H2d","H2e")):
        paired[base+"_to_"+candidate]={}
        for track_name in ("warm","empty_surface_cache"):
            ratios=[b["reports"][candidate][track_name]["latency"]["mean_ms"]/
                    b["reports"][base][track_name]["latency"]["mean_ms"] for b in blocks]
            paired[base+"_to_"+candidate][track_name]={
                "mean_latency_reduction_pct_by_block":[100*(1-r) for r in ratios],
                "median_paired_reduction_pct":100*(1-statistics.median(ratios))}
    return result,paired


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=ROOT/"outputs/m06b-dev-calibration-v1")
    p.add_argument("--cache-dir",type=Path,default=ROOT/".cache/strict")
    p.add_argument("--semantic-head",type=Path,default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--blocks",type=int,default=3)
    p.add_argument("--repeats",type=int,default=2)
    p.add_argument("--variant",choices=VARIANTS,help=argparse.SUPPRESS)
    p.add_argument("--worker-output",type=Path,help=argparse.SUPPRESS)
    a=p.parse_args()
    a.directory=a.directory.resolve()
    if not a.directory.is_relative_to((ROOT/"outputs").resolve()) or not 1<=a.repeats<=10 or not 1<=a.blocks<=6:
        p.error("Use DEV output directory, 1..10 repeats, 1..6 blocks")
    if a.variant:
        if not a.worker_output or a.worker_output.resolve().parent!=a.directory:
            p.error("Invalid worker output")
        worker(a)
        return
    if a.worker_output:
        p.error("Unexpected worker output")
    checked_inputs(a.directory)
    index=1
    while any(a.directory.glob(f"opt10-{index:02d}*")):
        index+=1
    prefix=f"opt10-{index:02d}"
    blocks=[]
    for i in range(a.blocks):
        sequence=block_order(i)
        reports={}
        for variant in sequence:
            path=a.directory/(prefix+f"-block{i+1:02d}-{variant}.json")
            subprocess.run([sys.executable,str(Path(__file__).resolve()),"--directory",str(a.directory),
                            "--cache-dir",str(a.cache_dir),"--semantic-head",str(a.semantic_head),
                            "--device",a.device,"--repeats",str(a.repeats),"--variant",variant,
                            "--worker-output",str(path)],check=True)
            reports[variant]=load(path)
        checks={v:gate(reports["H1"],reports[v]) for v in VARIANTS[1:]}
        blocks.append({"order":sequence,"checks":checks,"reports":reports})
        print(json.dumps({"block":i+1,"checks":checks},sort_keys=True),flush=True)
    summary,paired=aggregate(blocks)
    passed=all(c["passed"] for b in blocks for c in b["checks"].values())
    result={"status":"OPT10_DEV_EQUIVALENT" if passed else "OPT10_DEV_REJECTED",
            "scope":SCOPE,"records":185,"blocks":a.blocks,"repeats":a.repeats,
            "absolute_score_tolerance":ABS_TOL,"summary":summary,"paired":paired,
            "checks":[b["checks"] for b in blocks],"orders":[b["order"] for b in blocks],
            "limitations":["Repeated CAL, not independent TEST or unique-surface production workload.",
                           "Empty surface cache is not cold model/grammar startup.",
                           "Small number of process blocks; descriptive, not significance estimates.",
                           "Peak host RSS includes model load and validation; MPS snapshots not GPU peaks."]}
    path=a.directory/(prefix+".json")
    write(path,result)
    print(json.dumps({**result,"report":str(path)},sort_keys=True),flush=True)
    if not passed:
        raise SystemExit(1)


if __name__=="__main__":
    main()
