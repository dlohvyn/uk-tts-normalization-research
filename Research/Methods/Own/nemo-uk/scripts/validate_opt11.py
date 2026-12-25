"""OPT-11 native integration gate, separate from frozen v1.0.0 harness."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter

from compare_core_dev import ROOT, SCOPE, checked_inputs, sha, load, write
from benchmark_core_dev_comparison import expected, order, stats
from comparison_metrics import digest, decision_digest, compare_records
from freeze_core_dev import tree_digest, git, PACKAGES, package_version
from compare_core_dev_ablation import identity_key

PROFILES=("h1","h2d","h2e")


def verify_environment(meta, *, sync_overlay=False):
    import uk_tn_runtime
    from nemo_text_processing.text_normalization import uk
    from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
    from uk_tn_runtime.semantic_head import MODEL, MODEL_REV, load as load_head
    identity=meta["identity"]
    if git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Tracked worktree changes")
    source=ROOT/"uk"
    installed=Path(uk.__file__).resolve().parent
    desired=tree_digest(source)
    if not installed.samefile(source):
        raise ValueError("NeMo must use the repository uk/ link. See docs/setup.md")
    if sync_overlay:
        # Compatibility with the historical verification command. No copies needed.
        return {"status":"OPT11_OVERLAY_READY","grammar_sha256":desired}
    runtime_root=Path(uk_tn_runtime.__file__).resolve().parent
    runtime_hash=tree_digest(ROOT/"runtime/src/uk_tn_runtime")
    if tree_digest(runtime_root)!=runtime_hash:
        raise ValueError("Install the runtime in editable mode")
    head=Path(meta["config"]["semantic_head_path"])
    head_meta=load_head(str(head)).metadata
    stable={"grammar_fingerprint":fingerprint(),"semantic_head_sha256":sha(head),
            "semantic_training_sha256":head_meta["training_sha256"],"model":MODEL,"model_revision":MODEL_REV,
            "python":platform.python_version(),"platform":platform.system()+" "+platform.machine(),
            "packages":{n:package_version(n) for n in PACKAGES}}
    for k,v in stable.items():
        if v!=identity[k]:
            raise ValueError("Environment differs from OPT-10: "+k)
    return {"revision":git("rev-parse","HEAD"),"runtime_sha256":runtime_hash,
            "grammar_sha256":desired,**stable}


def reference(directory, prefix, profile, meta, manifest):
    aggregate=load(directory/(prefix+".json"))
    if (aggregate["status"]!="OPT10_DEV_EQUIVALENT" or aggregate["scope"]!=SCOPE
            or aggregate["records"]!=185 or aggregate["blocks"]!=3):
        raise ValueError("Expected qualified OPT-10 three-block report")
    variant={"h1":"H1","h2d":"H2d","h2e":"H2e"}[profile]
    path=directory/(prefix+"-block01-"+variant+".json")
    report=load(path)
    if (report["variant"]!=variant or report["scope"]!=SCOPE or report["records"]!=185
            or report["manifest_sha256"]!=sha(directory/"manifest.json")
            or report["quality_run_sha256"]!=sha(directory/"H1.run.json")
            or identity_key(report["identity"])!=identity_key(meta["identity"])
            or report["config"]!=meta["config"]):
        raise ValueError("OPT-10 worker reference mismatch")
    for f,h in report["sources"].items():
        if sha(ROOT/"scripts"/f)!=h:
            raise ValueError("Historical experiment source differs: "+f)
    return report,sha(path)


def validate(engine,inputs,outputs,sync,logical):
    records=[]
    original=engine.providers.semantic
    for row, output in zip(inputs,outputs,strict=True):
        semantic=[]
        logical.clear()
        def observed(record):
            result=original(record)
            semantic.append({"key":digest(record),"scores":result})
            return result
        engine.providers.semantic=observed
        try:
            sync()
            r=engine.normalize(row["text"],format_locale=row["format_locale"],include_analysis=True)
            sync()
        finally:
            del engine.providers.semantic
        if r.text!=output or r.initial_analysis is None or r.analysis is None:
            raise ValueError("Frozen output or analysis mismatch")
        if any(t.get("reason")=="hybrid_provider_error" for t in r.trace):
            raise ValueError("Provider error")
        records.append({"id":row["id"],"output_sha256":digest(r.text),
                        "decision_sha256":decision_digest(r),
                        "initial_analysis":digest(asdict(r.initial_analysis)),
                        "final_analysis":digest(asdict(r.analysis)),
                        "semantic_scores":digest(semantic),"semantic_calls":len(semantic),
                        "scores":list(logical)})
    return records


def worker(a,manifest,inputs,meta,outputs):
    from uk_tn_runtime import HybridRuntime,RuntimeConfig
    import torch
    identity=verify_environment(meta)
    ref,ref_hash=reference(a.directory,a.opt10_prefix,a.profile,meta,manifest)
    logical=[]
    def observe(key,s):
        logical.append({"key":digest(key),**asdict(s)})
    engine=HybridRuntime(RuntimeConfig(**meta["config"],optimization_profile=a.profile),
                         score_observer=observe)
    model=engine.providers._load_mlm()
    if model.device!=ref["device"]:
        raise ValueError("Device mismatch")
    sync=torch.cuda.synchronize if model.device=="cuda" else torch.mps.synchronize if model.device=="mps" else lambda:None
    records=validate(engine,inputs,outputs,sync,logical)
    previous=ref["validation"]
    checks=compare_records(previous,records)
    extra={k:sum(x[k]!=y[k] for x,y in zip(previous,records,strict=True)) for k in
           ("initial_analysis","final_analysis","semantic_scores","semantic_calls")}
    engine.score_observer=None
    start_rows,start_batches=model.masked_rows,model.forward_batches
    times=[]
    for i in order(len(inputs),1):
        row=inputs[i]
        sync()
        t=perf_counter()
        result=engine.normalize(row["text"],format_locale=row["format_locale"])
        sync()
        times.append(perf_counter()-t)
        if result.text!=outputs[i] or any(x.get("reason")=="hybrid_provider_error" for x in result.trace):
            raise ValueError("Timed output drift or provider error")
    workload={"masked_rows":model.masked_rows-start_rows,"forward_batches":model.forward_batches-start_batches}
    same_workload=all(workload[k]*ref["repeats"]==ref["warm"][k] for k in workload)
    batch=engine.providers._batcher
    batch_stats=batch.stats() if batch else None
    passed=checks["passed"] and not any(extra.values()) and same_workload and not (batch_stats and batch_stats["fallbacks"])
    result={"status":"OPT11_PROFILE_EQUIVALENT" if passed else "OPT11_PROFILE_REJECTED",
            "profile":a.profile,"records":len(inputs),"identity":identity,"config":asdict(engine.config),
            "reference_sha256":ref_hash,"checks":checks,"analysis_semantic_mismatches":extra,
            "same_neural_workload":same_workload,"workload":workload,"batch_stats":batch_stats,
            "probe_cache":engine.probe_cache.stats() if engine.probe_cache else None,
            "warm_latency":stats(times)}
    write(a.worker_output,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("identity","config")},sort_keys=True),flush=True)
    if not passed:
        raise SystemExit(1)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=ROOT/"outputs/m06b-dev-calibration-v1")
    p.add_argument("--opt10-prefix",default="opt10-01")
    p.add_argument("--sync-overlay", action="store_true", help="Verify the live uk/ link and exit")
    p.add_argument("--profile",choices=PROFILES,help=argparse.SUPPRESS)
    p.add_argument("--worker-output",type=Path,help=argparse.SUPPRESS)
    a=p.parse_args()
    a.directory=a.directory.resolve()
    if not a.directory.is_relative_to((ROOT/"outputs").resolve()) or not a.opt10_prefix.startswith("opt10-") or Path(a.opt10_prefix).name!=a.opt10_prefix:
        p.error("Invalid DEV directory or OPT-10 prefix")
    manifest,inputs=checked_inputs(a.directory)
    meta,outputs=expected(a.directory,"H1",manifest,inputs)
    if a.sync_overlay:
        print(json.dumps(verify_environment(meta,sync_overlay=True),sort_keys=True))
        return
    if a.profile:
        if not a.worker_output or a.worker_output.resolve().parent!=a.directory:
            p.error("Invalid worker path")
        worker(a,manifest,inputs,meta,outputs)
        return
    verify_environment(meta)
    index=1
    while any(a.directory.glob(f"opt11-{index:02d}*")):
        index+=1
    prefix=f"opt11-{index:02d}"
    reports={}
    for profile in PROFILES:
        path=a.directory/(prefix+"-"+profile+".json")
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--directory",str(a.directory),
                        "--opt10-prefix",a.opt10_prefix,"--profile",profile,"--worker-output",str(path)],check=True)
        reports[profile]=load(path)
    if any(r["identity"]!=reports["h1"]["identity"] for r in reports.values()):
        raise ValueError("Integrated worker identity mismatch")
    output=a.directory/(prefix+".json")
    write(output,{"status":"OPT11_DEV_EQUIVALENT","scope":SCOPE,"profiles":reports,
                  "records":len(inputs),"reference":a.opt10_prefix})
    print(json.dumps({"status":"OPT11_DEV_EQUIVALENT","profiles":list(PROFILES),"records":len(inputs),"report":str(output)}))


if __name__=="__main__":
    main()
