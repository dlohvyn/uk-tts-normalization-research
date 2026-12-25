"""Compare reusable provenance to the existing uncached relation."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from generate_context_dev import ROOT
from audit_cardinal_features import surface_provenance
from cardinal_feature_graphs import FeatureGraphs
from hybrid_runtime import ProvenanceCache
from run_tests import revision
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=ROOT/"outputs/feature-graph-reuse.json")
    a=p.parse_args()
    values=("2","4","21","25","103","742","2026","123456789012")
    t=perf_counter()
    reference=surface_provenance(values)
    reference_seconds=perf_counter()-t
    graph_provider=FeatureGraphs()
    cache=ProvenanceCache(capacity=4,builder=graph_provider)
    records=[]
    for phase in ("first_pass","evicted_replay"):
        for value in values:
            t=perf_counter()
            actual=cache.get(value)
            records.append({"phase":phase,"surface":value,"seconds":perf_counter()-t,
                            "match":actual==reference[value]})
    # Final repeated surface is still cached.
    t=perf_counter()
    actual=cache.get(values[-1])
    records.append({"phase":"lru_hit","surface":values[-1],"seconds":perf_counter()-t,
                    "match":actual==reference[values[-1]]})
    result={"scope":"ARCH05B_FEATURE_RELATION_PARITY","revision":revision(ROOT),
        "grammar_fingerprint":fingerprint(),"reference_bulk_seconds":reference_seconds,
        "records":records,"cache":cache.stats(),"graphs":graph_provider.stats(),
        "pass":all(r["match"] for r in records) and graph_provider.stats()["compiled_graphs"]==21}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if not result["pass"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
