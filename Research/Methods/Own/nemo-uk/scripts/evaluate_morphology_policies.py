"""Compare fixed morphology policies on existing provisional raw-text DEV.

No training, no threshold tuning, no independent TEST. Shared sentence
cache across policies; logical scoring workload, not latency comparison.
"""
import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path

from generate_context_dev import ROOT
from evaluate_hybrid import fixture,evaluate
from evaluate_contextual import summarize
from run_tests import revision
from uk_tn_runtime.runtime import RuntimeConfig,LocalProviders,ProvenanceCache
from uk_tn_runtime.selector import HybridSelector
from nemo_text_processing.text_normalization.uk.contextual_selection import normalize_contextual,select_analysis
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--semantic-head",type=Path,default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--cache-dir",required=True)
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/morphology-policies.json")
    a=p.parse_args()
    rows,hashes=fixture()
    providers=LocalProviders(RuntimeConfig(mode="hybrid_pll",
        semantic_head_path=str(a.semantic_head),device=a.device))
    provenance=ProvenanceCache()
    policies=(("none","none",0.),("hard","hard",0.),
              ("soft_1","soft",1.),("soft_2","soft",2.),("soft_4","soft",4.))
    records={name:[] for name,_,_ in policies}
    for row in rows:
        analysis,_=normalize_contextual(row["text"],format_locale=row.get("format_locale"),
                                       cache_dir=a.cache_dir,max_candidates=32)
        cache={}
        for name,policy,penalty in policies:
            selector=HybridSelector(semantic=providers.semantic,score=providers.score,
                parser=providers,provenance=provenance,morphology_policy=policy,
                morphology_penalty=penalty,cache=cache)
            selection=select_analysis(analysis,selector)
            result=evaluate(row,analysis,selection)
            result["trace"]=selector.trace
            records[name].append(result)
    metrics={}
    for name,values in records.items():
        traces=[t for r in values for t in r["trace"]]
        metrics[name]={"overall":summarize(values),
            "logical_masked_rows":sum(t["masked_rows"] for t in traces),
            "original_candidates":sum(len(t.get("original_candidates",[])) for t in traces),
            "retained_candidates":sum(len(t.get("retained_candidates",[])) for t in traces),
            "extra_selected_spans":sum(r["extra_selected_spans"] for r in values),
            "decision_reasons":dict(Counter(t["reason"] for t in traces)),
            "changed_outputs_vs_none":sum(r["output"]!=base["output"]
                for r,base in zip(values,records["none"],strict=True))}
    report={"scope":"ARCH06_MORPHOLOGY_POLICY_PROVISIONAL_DEV",
        "revision":revision(ROOT),"grammar_fingerprint":fingerprint(),
        "dataset_hashes":hashes,"policies":[{"name":n,"policy":p,"penalty":v} for n,p,v in policies],
        "providers":providers.metadata,"provenance":provenance.stats(),
        "metrics":metrics,"records":records}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for name,m in metrics.items():
        print(name,m["overall"]["end_to_end_span_success"],
              m["overall"]["exact_sentence_success"],m["logical_masked_rows"])
    print(a.output)


if __name__=="__main__":
    main()
