"""Verify installed package against original LM-16 outputs; no TEST claim."""
import argparse
import json
from pathlib import Path

from generate_context_dev import ROOT
from evaluate_hybrid import fixture
from uk_tn_runtime.runtime import HybridRuntime, RuntimeConfig, LocalProviders, ProvenanceCache, MODES
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
from run_tests import revision


def decision_signature(decisions):
    if decisions is None:
        return None
    return [[d.span.start,d.span.end,d.status,d.reason,
             [d.choice.alternative_id,d.choice.candidate_index] if d.choice else None] for d in decisions]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,default=ROOT/"outputs/hybrid-performance.json")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/runtime-parity-arch05b4.json")
    p.add_argument("--cache-dir",required=True)
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--semantic-head",required=True,help="Path to a compatible JSON semantic head")
    p.add_argument("--separate-backbone",action="store_true")
    a=p.parse_args()
    ref=json.loads(a.reference.read_bytes())
    rows,hashes=fixture()
    if (ref["scope"]!="WARM_KNOWN_SURFACE_DEV_BENCHMARK_NOT_INDEPENDENT_TEST" or
        ref["dataset_hashes"]!=hashes or ref["grammar_fingerprint"]!=fingerprint() or
        any(not ref["metrics"][m]["output_stable"] for m in MODES)):
        p.error("Incompatible or unstable LM-16 reference")
    # Providers shared for model initialization only; each sentence gets
    # fresh selector cache. Provenance starts empty; no corpus prescan.
    providers=LocalProviders(RuntimeConfig(device=a.device,semantic_head_path=a.semantic_head,shared_backbone=not a.separate_backbone))
    result={"scope":"ARCH05B4_PACKAGED_RUNTIME_PARITY_DEV","revision":revision(ROOT),
            "reference_revision":ref["revision"],"shared_backbone":not a.separate_backbone,"dataset_hashes":hashes,"modes":{}}
    for mode in MODES:
        runtime=HybridRuntime(RuntimeConfig(mode=mode,device=a.device,cache_dir=a.cache_dir,semantic_head_path=a.semantic_head,shared_backbone=not a.separate_backbone),
                              providers=providers,provenance=ProvenanceCache())
        old=ref["runs"][mode][0]["records"]
        if [r["id"] for r in old]!=[r["id"] for r in rows]:
            raise ValueError("Record order mismatch")
        checks=[]
        for r,expected in zip(rows,old,strict=True):
            actual=runtime.normalize(r["text"],format_locale=r.get("format_locale"))
            signature=decision_signature(actual.decisions)
            checks.append({"id":r["id"],"output":actual.text,"expected":expected["output"],
                           "output_match":actual.text==expected["output"],
                           "decision_match":signature==expected["decisions"],
                           "seconds_including_lazy_setup":actual.seconds})
        result["modes"][mode]={"records":checks,
            "output_matches":sum(c["output_match"] for c in checks),
            "decision_matches":sum(c["decision_match"] for c in checks),
            "total":len(checks),"provenance":runtime.provenance.stats()}
    result["providers"]=providers.metadata
    result["provider_prepare_seconds"]=providers.prepare_seconds
    result["pass"]=all(v["output_matches"]==v["decision_matches"]==v["total"]
                       for v in result["modes"].values())
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for mode,v in result["modes"].items():
        print(mode,v["output_matches"],v["decision_matches"],"/",v["total"])
    print(a.output)
    if not result["pass"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
