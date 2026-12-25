"""LM-16 independent warm latency benchmark on the frozen LM-15 DEV fixture.

Model setup and corpus-level provenance precomputation excluded from
warm latency, reported separately. No cross-record or cross-mode score
cache. Not a cold start, production throughput, or independent TEST.
"""
import argparse
import hashlib
import json
import math
import platform
from pathlib import Path
import random
import statistics
from time import perf_counter

from evaluate_hybrid import MODEL, MODEL_REV, fixture, evaluate
from generate_context_dev import ROOT
from generate_context_dev_v02 import generate
from context_encoder import Encoder
from mlm_resolver import LocalMLM
from ud_morphology import SpacyAdapter
from audit_cardinal_features import surface_provenance
from hybrid_selector import HybridSelector, shape_for
from nemo_text_processing.text_normalization.uk.contextual_selection import normalize_contextual, select_analysis
from nemo_text_processing.text_normalization.uk.class_routed import normalize_routed
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
from run_tests import revision, package_version

MODES=("deterministic_routed","rules","hybrid_pll","hybrid_spacy_pll")


def quantile(values, q):
    if not values or not 0<=q<=1:
        raise ValueError("Nonempty values and valid quantile required")
    v=sorted(values)
    i=(len(v)-1)*q
    lo,hi=math.floor(i),math.ceil(i)
    return v[lo]+(v[hi]-v[lo])*(i-lo)


def timing_stats(values):
    if not values or any(not math.isfinite(x) or x<0 for x in values):
        raise ValueError("Invalid timing samples")
    return {"samples":len(values),"mean_ms":statistics.mean(values)*1000,
            "median_ms":statistics.median(values)*1000,
            "p95_ms":quantile(values,.95)*1000,"max_ms":max(values)*1000,
            "total_seconds":sum(values)}


def schedule(repeats, seed=42):
    """Rotate order between repetitions to reduce fixed-order bias."""
    if not 1<=repeats<=20:
        raise ValueError("repeats must be 1..20")
    order=list(MODES)
    random.Random(seed).shuffle(order)
    return [order[i%len(order):]+order[:i%len(order)] for i in range(repeats)]


def synchronize(device):
    if device=="mps":
        import torch
        torch.mps.synchronize()
    elif device=="cuda":
        import torch
        torch.cuda.synchronize()


def summarize_runs(runs):
    if not runs:
        raise ValueError("No measured runs")
    samples=[r for run in runs for r in run["records"]]
    ids=[r["id"] for r in runs[0]["records"]]
    for run in runs:
        if [r["id"] for r in run["records"]]!=ids:
            raise ValueError("Record order mismatch")
    stable=all([(r["output"],r.get("decisions")) for r in run["records"]]
               ==[(r["output"],r.get("decisions")) for r in runs[0]["records"]] for run in runs)
    return {"output_stable":stable,
            "exact_sentence_success":{"numerator":sum(r["exact_sentence"] for r in runs[0]["records"]),
                                      "denominator":len(ids)},
            "latency":timing_stats([r["seconds"] for r in samples]),
            "analysis_latency":timing_stats([r["analysis_seconds"] for r in samples]),
            "selection_latency":timing_stats([r["selection_seconds"] for r in samples]),
            "provider_calls":{k:sum(r["provider_calls"][k] for r in samples)
                              for k in ("semantic","parser","pll")},
            "masked_rows_per_run":[run["masked_rows"] for run in runs],
            "forward_batches_per_run":[run["forward_batches"] for run in runs]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-dir",required=True)
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--local-files-only",action="store_true")
    p.add_argument("--repeats",type=int,default=4)
    p.add_argument("--warmup",type=int,default=1)
    p.add_argument("--output",type=Path,default=ROOT/"outputs/hybrid-performance.json")
    a=p.parse_args()
    if not 1<=a.repeats<=20 or not 1<=a.warmup<=3:
        p.error("repeats 1..20; warmup 1..3")
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    rows,hashes=fixture()
    train=[r for r in generate() if r["split"]=="train"]
    start=perf_counter()
    encoder=Encoder(MODEL,MODEL_REV,a.device,16,128,a.local_files_only)
    x,_=encoder.encode(train,"original")
    head=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,class_weight="balanced",random_state=42))
    head.fit(x["sentence_mean"],[r["decision"] for r in train])
    semantic_prepare_seconds=perf_counter()-start
    def semantic(record):
        x,_=encoder.encode([record],"original")
        return dict(zip(head.classes_,map(float,head.predict_log_proba(x["sentence_mean"])[0])))
    scorer=LocalMLM(MODEL,revision=MODEL_REV,device=a.device,local_files_only=a.local_files_only)
    start=perf_counter()
    parser=SpacyAdapter()
    parser_load_seconds=perf_counter()-start
    # Provenance is corpus-precomputed from raw detection, not gold.
    # This benchmark deliberately measures warm known-surface operation.
    start=perf_counter()
    surfaces=set()
    for r in rows:
        analysis,_=normalize_contextual(r["text"],format_locale=r.get("format_locale"),
                                        cache_dir=a.cache_dir,max_candidates=32)
        primary=next(p for p in analysis.paths if p.primary)
        for s in primary.spans:
            if s.semiotic_class is not None and shape_for(s.surface,s.format_locale)=="integer":
                if any(alt.span.semiotic_class=="CARDINAL" and
                       (alt.span.start,alt.span.end)==(s.start,s.end) for alt in analysis.alternatives):
                    surfaces.add(s.surface)
    provenance=surface_provenance(surfaces) if surfaces else {}
    provenance_prepare_seconds=perf_counter()-start

    def run(mode):
        measured=[]
        before_rows,before_batches=scorer.masked_rows,scorer.forward_batches
        for r in rows:
            calls={"semantic":0,"parser":0,"pll":0}
            def predict(record):
                calls["semantic"]+=1
                return semantic(record)
            def score(*args):
                calls["pll"]+=1
                return scorer.score(*args)
            class Parser:
                def parse(self,text):
                    calls["parser"]+=1
                    return parser.parse(text)
            synchronize(scorer.device)
            start=perf_counter()
            if mode=="deterministic_routed":
                output=normalize_routed(r["text"],profile="strict",
                          format_locale=r.get("format_locale"),cache_dir=a.cache_dir)
                mid=perf_counter()
                decisions=None
            else:
                analysis,base=normalize_contextual(r["text"],format_locale=r.get("format_locale"),
                                            cache_dir=a.cache_dir,max_candidates=32)
                mid=perf_counter()
                if mode=="rules":
                    selection=base
                else:
                    selector=HybridSelector(semantic=predict,score=score,parser=Parser(),
                        provenance=provenance,use_morphology=mode=="hybrid_spacy_pll",cache={})
                    selection=select_analysis(analysis,selector)
                output=selection.text
                decisions=[(d.span.start,d.span.end,d.status,d.reason,
                    (d.choice.alternative_id,d.choice.candidate_index) if d.choice else None)
                    for d in selection.decisions]
            synchronize(scorer.device)
            end=perf_counter()
            # Evaluation/serialization is outside latency measurement.
            item={"id":r["id"],"output":output,"decisions":decisions,
                  "seconds":end-start,"analysis_seconds":mid-start,"selection_seconds":end-mid,
                  "provider_calls":calls,"exact_sentence":output in r["accepted_outputs"]}
            if mode!="deterministic_routed":
                item["evaluation"]=evaluate(r,analysis,selection)
            measured.append(item)
        return {"records":measured,"masked_rows":scorer.masked_rows-before_rows,
                "forward_batches":scorer.forward_batches-before_batches}

    warmup_seconds=0.
    for _ in range(a.warmup):
        start=perf_counter()
        for mode in MODES:
            run(mode)
        warmup_seconds+=perf_counter()-start
    order=schedule(a.repeats)
    results={m:[] for m in MODES}
    for i,modes in enumerate(order):
        for mode in modes:
            results[mode].append(run(mode))
        print("Measured repetition",i+1,"/",a.repeats,flush=True)
    report={"scope":"WARM_KNOWN_SURFACE_DEV_BENCHMARK_NOT_INDEPENDENT_TEST",
        "revision":revision(ROOT),"grammar_fingerprint":fingerprint(),
        "dataset_hashes":hashes,"semantic_train_sha256":hashlib.sha256(
            json.dumps(train,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
        "platform":platform.platform(),"machine":platform.machine(),
        "model":MODEL,"encoder_revision":encoder.revision,"mlm_revision":scorer.revision,
        "device":scorer.device,"parser":parser.metadata,"torch":package_version("torch"),
        "transformers":package_version("transformers"),"sklearn":package_version("scikit-learn"),
        "semantic_prepare_seconds":semantic_prepare_seconds,"mlm_load_seconds":scorer.load_seconds,
        "parser_load_seconds":parser_load_seconds,"provenance_prepare_seconds_including_analysis":provenance_prepare_seconds,
        "provenance_surfaces":sorted(surfaces),"warmup_passes":a.warmup,"warmup_seconds":warmup_seconds,
        "repeats":a.repeats,"mode_order":order,"max_candidates":32,
        "metrics":{m:summarize_runs(v) for m,v in results.items()},"runs":results}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for m,v in report["metrics"].items():
        print(m,v["exact_sentence_success"],v["latency"],"stable",v["output_stable"])
    print(a.output)


if __name__=="__main__":
    main()
