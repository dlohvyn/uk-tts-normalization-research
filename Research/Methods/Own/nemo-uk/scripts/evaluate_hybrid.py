"""Raw-text integrated hybrid DEV smoke; no oracle spans/classes in inference."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from time import perf_counter

from generate_context_dev import ROOT
from generate_context_dev_v02 import generate
from context_encoder import Encoder
from mlm_resolver import LocalMLM
from ud_morphology import SpacyAdapter
from audit_cardinal_features import surface_provenance
from rank_cardinal_morph import validate_records
from hybrid_selector import HybridSelector, shape_for
from evaluate_contextual import evaluate_record, summarize
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    normalize_contextual,select_analysis,
)
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
from run_tests import revision,package_version

MODEL="ukr-models/xlm-roberta-base-uk"
MODEL_REV="e68ebff4c43f1a9db1027f728508a984b34dd224"


def fixture():
    """Reuse previous provisional DEV fixtures; not new held-out evidence."""
    raw=(ROOT/"data/lm-dev.jsonl").read_bytes()
    morph_raw=(ROOT/"data/cardinal-morph-dev.jsonl").read_bytes()
    rows=[json.loads(l) for l in raw.decode().splitlines() if l.strip()]
    for r in validate_records([json.loads(l) for l in morph_raw.decode().splitlines() if l.strip()]):
        rows.append({"id":r["id"],"text":r["text"],
                     "targets":[{"start":r["start"],"end":r["end"],"surface":r["surface"],
                                 "accepted":[{"class":"CARDINAL","interpretation":None,"text":t}
                                             for t in r["accepted"]]}],
                     "accepted_outputs":[r["text"][:r["start"]]+t+r["text"][r["end"]:]
                                         for t in r["accepted"]]})
    return rows, {"lm_dev":hashlib.sha256(raw).hexdigest(),
                  "cardinal_morph_dev":hashlib.sha256(morph_raw).hexdigest()}


def evaluate(record,analysis,selection):
    result=evaluate_record(record,analysis,selection)
    # Count selected spans which do not exactly match an annotated
    # normalizable target; overlaps with KEEP also counted separately.
    allowed={(t["start"],t["end"]) for t in record["targets"] if not t.get("preserve",False)}
    result["extra_selected_spans"]=sum(d.choice is not None and
        (d.span.start,d.span.end) not in allowed for d in selection.decisions)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-dir")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--local-files-only",action="store_true")
    p.add_argument("--semantic-margin",type=float,default=0.)
    p.add_argument("--pll-margin",type=float,default=0.)
    p.add_argument("--output",type=Path,default=ROOT/"outputs/hybrid-dev.json")
    a=p.parse_args()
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
    analyses=[]
    surfaces=set()
    start=perf_counter()
    for r in rows:
        analysis,baseline=normalize_contextual(r["text"],format_locale=r.get("format_locale"),
                                              cache_dir=a.cache_dir,max_candidates=32)
        analyses.append((r,analysis,baseline))
        primary=next(p for p in analysis.paths if p.primary)
        for s in primary.spans:
            if s.semiotic_class is not None and shape_for(s.surface,s.format_locale)=="integer":
                if any(alt.span.semiotic_class=="CARDINAL" and
                       (alt.span.start,alt.span.end)==(s.start,s.end) for alt in analysis.alternatives):
                    surfaces.add(s.surface)
    analysis_seconds=perf_counter()-start
    start=perf_counter()
    provenance=surface_provenance(surfaces) if surfaces else {}
    provenance_seconds=perf_counter()-start
    results={name:[] for name in ("rules","hybrid_pll","hybrid_spacy_pll")}
    traces=[]
    start=perf_counter()
    for r,analysis,baseline in analyses:
        results["rules"].append(evaluate(r,analysis,baseline))
        cache={} # same sentence/model only; reuse scores across ablations
        for name,morph in (("hybrid_pll",False),("hybrid_spacy_pll",True)):
            selector=HybridSelector(semantic=semantic,score=scorer.score,parser=parser,
                provenance=provenance,use_morphology=morph,cache=cache,
                semantic_margin=a.semantic_margin,pll_margin=a.pll_margin)
            selection=select_analysis(analysis,selector)
            results[name].append(evaluate(r,analysis,selection))
            traces.append({"id":r["id"],"mode":name,"trace":selector.trace})
    selection_seconds=perf_counter()-start
    metrics={}
    for name,values in results.items():
        subset_metrics={}
        for subset in ("lm_dev","cardinal_morph_dev"):
            group=[r for r in values if (r["id"].startswith("morph-"))==(subset=="cardinal_morph_dev")]
            subset_metrics[subset]=summarize(group)
        metrics[name]={"overall":summarize(values),"subsets":subset_metrics,
                       "extra_selected_spans":sum(r["extra_selected_spans"] for r in values),
                       "logical_masked_rows":sum(t["masked_rows"] for v in traces if v["mode"]==name for t in v["trace"]),
                       "decision_reasons":dict(Counter(t["reason"] for v in traces if v["mode"]==name for t in v["trace"]))}
    report={"scope":"INTEGRATED_PROVISIONAL_DEV_SMOKE","revision":revision(ROOT),
            "grammar_fingerprint":fingerprint(),"dataset_hashes":hashes,
            "semantic_train_sha256":hashlib.sha256(json.dumps(train,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
            "semantic_train_count":len(train),"model":MODEL,"encoder_revision":encoder.revision,
            "mlm_revision":scorer.revision,"device":scorer.device,"parser":parser.metadata,
            "torch":package_version("torch"),"transformers":package_version("transformers"),
            "sklearn":package_version("scikit-learn"),"semantic_margin":a.semantic_margin,
            "pll_margin":a.pll_margin,"max_candidates":32,
            "semantic_prepare_seconds":semantic_prepare_seconds,"mlm_load_seconds":scorer.load_seconds,
            "parser_load_seconds":parser_load_seconds,"analysis_seconds":analysis_seconds,
            "provenance_seconds":provenance_seconds,"selection_seconds_shared_cache":selection_seconds,
            "actual_masked_rows_shared_cache":scorer.masked_rows,"actual_forward_batches":scorer.forward_batches,
            "metrics":metrics,"records":results,"traces":traces}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for mode,m in metrics.items():
        print(mode,m["overall"]["end_to_end_span_success"],m["overall"]["preserve_success"],
              "logical masked rows",m["logical_masked_rows"])
    print(a.output)


if __name__=="__main__":
    main()
