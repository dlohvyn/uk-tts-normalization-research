"""OPT-04B: H2d vs H2e (equal-length cross-candidate packing), DEV only."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

# Shared tools remain in the active repository.
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts"))
from compare_core_dev import ROOT, SCOPE, checked_inputs, runtime, sha, write, load
from compare_core_dev_ablation import identity_key
from benchmark_core_dev_comparison import expected, order, stats
from comparison_metrics import digest, decision_digest, compare_records, ABS_TOL
from opt04b_batching import Batcher, selector_type
from opt04a_projection import provider_type
from opt03a_probe_cache import ProbeCache
from profile_core_hybrid import memory
from opt03b_path_reuse import PathReuse
from opt05a_encoder import encoder_type, PoolObserver

VARIANTS = ("H2d", "H2e")
CAPACITY = 128


def counter_delta(a,b):
    return {k:b[k]-a[k] for k in ("hits","misses","evictions","failures","probe_seconds")}


def validation_pass(engine, inputs, outputs, sync, batcher):
    records=[]
    for row, output in zip(inputs,outputs,strict=True):
        sync()
        semantic=[]
        scores=[]
        batcher.observer=lambda key,s: scores.append({"key":digest(key),**asdict(s)})
        original=engine.providers.semantic
        def observed(record):
            result=original(record)
            semantic.append({"key":digest(record),"scores":result})
            return result
        with patch.object(engine.providers,"semantic",observed):
            result=engine.normalize(row["text"],format_locale=row["format_locale"],include_analysis=True)
        batcher.observer=None
        sync()
        if result.text!=output:
            raise ValueError("Output differs from frozen H1")
        if result.analysis is None or result.initial_analysis is None:
            raise ValueError("Missing analysis")
        if any(t.get("reason")=="hybrid_provider_error" for t in result.trace):
            raise ValueError("Provider error")
        records.append({"id":row["id"],"output":digest(result.text),
                        "decision":decision_digest(result),"semantic_scores":digest(semantic),
                        "semantic_calls":len(semantic),"scores":scores,
                        "output_sha256":digest(result.text),"decision_sha256":decision_digest(result),
                        "initial_analysis":digest(asdict(result.initial_analysis)),
                        "final_analysis":digest(asdict(result.analysis))})
    return records


def timed_pass(engine,inputs,outputs,indices,sync):
    times=[]
    for i in indices:
        row=inputs[i]
        sync()
        t=perf_counter()
        result=engine.normalize(row["text"],format_locale=row["format_locale"])
        sync()
        times.append(perf_counter()-t)
        if result.text!=outputs[i]:
            raise ValueError("Warm output drift")
    return times


def worker(a):
    from nemo_text_processing.text_normalization.uk import hypothesis_analysis as ha
    from uk_tn_runtime import runtime as rt
    import torch
    manifest,inputs=checked_inputs(a.directory)
    meta,outputs=expected(a.directory,"H1",manifest,inputs)
    engine,identity,config=runtime("H1",a.cache_dir,a.device,a.semantic_head)
    if identity_key(identity)!=identity_key(meta["identity"]) or config!=meta["config"]:
        raise ValueError("Frozen runtime/config mismatch")
    engine.providers=provider_type()(engine.config)
    model=engine.providers._load_mlm()
    device=model.device
    sync=torch.cuda.synchronize if device=="cuda" else torch.mps.synchronize if device=="mps" else lambda:None
    sync()
    cache=ProbeCache(ha.probe_span,CAPACITY)
    paths=PathReuse(ha._path_candidates,reuse=True)
    Encoder, sentence_only=encoder_type()
    pool=PoolObserver(sentence_only,reduced=True)
    batcher=Batcher(model,enabled=a.variant=="H2e")
    selector=selector_type(batcher)
    def observed_encode(self, records, mode):
        return pool(self, records, mode)
    snapshots={"model_loaded":memory(torch,device)}
    with patch.object(ha,"probe_span",cache), patch.object(ha,"_path_candidates",paths), patch.object(Encoder,"encode",observed_encode), patch.object(rt,"HybridSelector",selector):
        validation=validation_pass(engine,inputs,outputs,sync,batcher)
        initial=cache.stats()
        snapshots["after_validation"]=memory(torch,device)
        # Warm track: reuse the prior validation pass's surface cache.
        before=cache.stats()
        path_before=paths.stats()
        pool_before=pool.stats()
        batch_before=batcher.stats()
        counts=(model.masked_rows,model.forward_batches)
        warm=[]
        for repeat in range(1,a.repeats+1):
            warm.extend(timed_pass(engine,inputs,outputs,order(len(inputs),repeat),sync))
        warm_stats=cache.stats()
        warm_workload=counter_delta(before,warm_stats)
        warm_paths={k:v-path_before[k] for k,v in paths.stats().items()}
        warm_pool={k:v-pool_before[k] for k,v in pool.stats().items()}
        warm_batch={k:v-batch_before[k] for k,v in batcher.stats().items()}
        neural={"masked_rows":model.masked_rows-counts[0],"forward_batches":model.forward_batches-counts[1]}
        snapshots["after_warm"]=memory(torch,device)
        # Cold surface-cache track: existing disk/model/feature caches remain
        # warm, but the experimental probe cache starts empty each pass.
        empty=[]
        empty_workload=[]
        for repeat in range(1,a.repeats+1):
            cache.clear_entries()
            before=cache.stats()
            empty.extend(timed_pass(engine,inputs,outputs,order(len(inputs),repeat),sync))
            empty_workload.append(counter_delta(before,cache.stats()))
        snapshots["after_empty_cache"]=memory(torch,device)
        # Exercise the populated cache with complete analysis capture too.
        repeated=validation_pass(engine,inputs,outputs,sync,batcher)
        if repeated!=validation:
            raise ValueError("Analysis or decision drift within variant")
    report={"variant":a.variant,"scope":SCOPE,"records":len(inputs),"repeats":a.repeats,
            "identity":identity,"config":config,"device":device,
            "input_manifest_sha256":sha(a.directory/"manifest.json"),
            "quality_run_sha256":sha(a.directory/"H1.run.json"),
            "cache_sha256":sha(Path(__file__).with_name("opt03a_probe_cache.py")),
            "projection_sha256":sha(Path(__file__).with_name("opt04a_projection.py")),
            "validation":validation,"validation_cache":initial,"warm_cache":warm_stats,
            "warm_cache_delta":warm_workload,"warm_latency":stats(warm),
            "empty_surface_cache_latency":stats(empty),"empty_surface_cache_deltas":empty_workload,
            "warm_neural_workload":neural,"warm_path_workload":warm_paths,"warm_encoder_workload":warm_pool,"warm_batch_workload":warm_batch,
            "batch_sha256":sha(Path(__file__).with_name("opt04b_batching.py")),
            "pool_sha256":sha(Path(__file__).with_name("opt05a_encoder.py")),
            "path_reuse_sha256":sha(Path(__file__).with_name("opt03b_path_reuse.py")),"memory":snapshots,"output_matches_frozen_h1":True}
    write(a.worker_output,report)
    print(json.dumps({k:v for k,v in report.items() if k not in (
        "validation","identity","config","scope","input_manifest_sha256","quality_run_sha256",
        "cache_sha256","projection_sha256")},sort_keys=True),flush=True)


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
        if not a.worker_output or a.worker_output.resolve().parent!=a.directory:
            p.error("Invalid worker output")
        worker(a)
        return
    if a.worker_output:
        p.error("Unexpected worker output")
    checked_inputs(a.directory)
    index=1
    while any(a.directory.glob(f"opt04b-{index:02d}*")):
        index+=1
    prefix=f"opt04b-{index:02d}"
    reports={}
    sequence=tuple(reversed(VARIANTS)) if a.reverse else VARIANTS
    for variant in sequence:
        path=a.directory/(prefix+"-"+variant+".json")
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--directory",str(a.directory),
                        "--cache-dir",str(a.cache_dir),"--semantic-head",str(a.semantic_head),
                        "--device",a.device,"--repeats",str(a.repeats),"--variant",variant,
                        "--worker-output",str(path)],check=True)
        reports[variant]=load(path)
    base,new=(reports[v] for v in VARIANTS)
    for key in ("identity","config","device","input_manifest_sha256","quality_run_sha256",
                "cache_sha256","projection_sha256","path_reuse_sha256","pool_sha256","batch_sha256","repeats"):
        if base[key]!=new[key]:
            raise ValueError("Worker identity mismatch: "+key)
    aa,bb=base["validation"],new["validation"]
    if len(aa)!=185 or [x["id"] for x in aa]!=[x["id"] for x in bb]:
        raise ValueError("Validation inventory mismatch")
    mismatches={k:sum(x[k]!=y[k] for x,y in zip(aa,bb,strict=True))
                for k in ("output","decision","initial_analysis","final_analysis","semantic_scores","semantic_calls")}
    bc,nc=base["warm_cache_delta"],new["warm_cache_delta"]
    same_attempts=bc["hits"]+bc["misses"]==nc["hits"]+nc["misses"]
    same_neural=base["warm_neural_workload"]["masked_rows"]==new["warm_neural_workload"]["masked_rows"]
    saved_batches=base["warm_neural_workload"]["forward_batches"]-new["warm_neural_workload"]["forward_batches"]
    batch=new["warm_batch_workload"]
    score_checks=compare_records(aa,bb)
    batch_count_matches=saved_batches==batch["sequential_batches"]-batch["packed_batches"]
    effective=saved_batches>0 and batch["packed_groups"]>0
    same_cache=all(bc[k]==nc[k] for k in ("hits","misses","evictions","failures"))
    bp,np=base["warm_path_workload"],new["warm_path_workload"]
    same_path_calls=all(bp[k]==np[k] for k in ("calls","nonempty_calls"))
    same_compositions=bp["logical_classifier_compositions"]==np["logical_classifier_compositions"]
    be,ne=base["warm_encoder_workload"],new["warm_encoder_workload"]
    same_encoder_calls=all(be[k]==ne[k] for k in ("calls","records"))
    same_pooling=be["pooled_vectors"]==ne["pooled_vectors"] and ne["records"]>0
    passed=(not any(mismatches.values()) and same_attempts and same_neural and same_cache
            and same_path_calls and same_compositions and same_encoder_calls and same_pooling
            and score_checks["passed"] and batch_count_matches and batch["fallbacks"]==0
            and bc["failures"]==nc["failures"]==0)
    result={"status":("OPT04B_DEV_EQUIVALENT" if effective else "OPT04B_DEV_EQUIVALENT_NO_BATCH_GAIN") if passed else "OPT04B_DEV_REJECTED",
            "records":185,"scope":SCOPE,"order":sequence,"checks":{"passed":passed,
            "mismatches":mismatches,"same_probe_attempts":same_attempts,
            "same_masked_rows":same_neural,"same_cache_workload":same_cache,
            "same_path_calls":same_path_calls,"same_classifier_compositions":same_compositions,
            "same_encoder_calls":same_encoder_calls,"same_pooled_vectors":same_pooling,
            "score_checks":score_checks,"absolute_score_tolerance":ABS_TOL,
            "forward_batches_saved":saved_batches,"batch_count_matches":batch_count_matches,
            "batching_effective":effective,"warm_batch_fallbacks":batch["fallbacks"]},"reports":{v:{k:x for k,x in r.items()
             if k!="validation"} for v,r in reports.items()},
            "limitations":["Repeated CAL, not unseen surfaces or TEST.",
                           "Empty surface cache at pass start, not cold graph/model startup.",
                           "Single process per variant, fixed order unless reversed.",
                           "Equal-length packing only; no padding or batch-budget changes."]}
    path=a.directory/(prefix+".json")
    write(path,result)
    print(json.dumps({"status":result["status"],"checks":result["checks"],"report":str(path)},sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__=="__main__":
    main()
