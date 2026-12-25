"""Evaluate parser-predicted CARDINAL morphology on archived LM-11/12 candidates.

Uses oracle class/span only. No gold features in prediction/filtering.
No Pynini or MLM inference required. Synthetic DEV diagnostic, not TEST.
"""
import argparse
from collections import defaultdict, Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from time import perf_counter

from generate_context_dev import ROOT
from rank_cardinal_morph import validate_records, winner
from audit_cardinal_features import validate_archive
from ud_morphology import predict_features, SpacyAdapter, StanzaAdapter

STRATEGIES=("direct","dependency")
POLICIES=("unfiltered","predicted_case","predicted_features")


def read_inputs(raw, scores_raw, audit_raw):
    records=validate_records([json.loads(l) for l in raw.decode().splitlines() if l.strip()])
    scores=json.loads(scores_raw)
    audit=json.loads(audit_raw)
    digest=hashlib.sha256(raw).hexdigest()
    if (audit["scope"]!="ORACLE_FEATURE_PROVISIONAL_DEV_NOT_RUNTIME_ACCURACY" or
        audit["dataset_sha256"]!=digest or
        audit["scores_sha256"]!=hashlib.sha256(scores_raw).hexdigest() or
        audit["grammar_fingerprint"]!=scores["grammar_fingerprint"] or
        audit["source_revision"]!=scores["revision"]):
        raise ValueError("Incompatible LM-12 provenance archive")
    validate_archive(scores,records,digest,audit["grammar_fingerprint"])
    archived={r["id"]:r for r in scores["records"]}
    provenance=audit["surface_provenance"]
    for r in records:
        candidates={c["text"] for c in archived[r["id"]]["candidates"]}
        if set(provenance[r["surface"]])!=candidates or any(not v for v in provenance[r["surface"]].values()):
            raise ValueError("Incomplete feature provenance")
        for bundles in provenance[r["surface"]].values():
            for b in bundles:
                if (b["case"] not in ("nom","gen","dat","acc","ins","loc") or b["gender"] not in ("m","f","n") or
                    (b["animacy"] not in ("animate","inanimate") if b["case"]=="acc" else b["animacy"] is not None)):
                    raise ValueError("Invalid provenance bundle")
    return records,archived,provenance,digest


def permits(bundle, predicted, policy):
    if policy not in POLICIES:
        raise ValueError("Unknown filter policy")
    if policy=="unfiltered":
        return True
    if predicted["case"] is not None and bundle["case"]!=predicted["case"]:
        return False
    if policy=="predicted_case":
        return True
    if predicted["gender"] is not None and bundle["gender"]!=predicted["gender"]:
        return False
    # Apply animacy only on accusative branches, even if case unknown.
    if bundle["case"]=="acc" and predicted["animacy"] is not None:
        return bundle["animacy"]==predicted["animacy"]
    return True


def select(candidates, provenance, predicted, policy):
    if {c["text"] for c in candidates}!=set(provenance):
        raise ValueError("Candidate/provenance mismatch")
    retained=[c for c in candidates if any(permits(b,predicted,policy) for b in provenance[c["text"]])]
    # Empty -> abstain. Unknown -> no restriction. Singleton -> bypass
    # scoring. Multiple -> replay fixed full-context PLL, tie abstains.
    selected=retained[0]["text"] if len(retained)==1 else winner(retained,"pll")
    return {"selected":selected,"retained":[c["text"] for c in retained],
            "reason":"empty_filter" if not retained else "singleton" if len(retained)==1 else "pll_replay",
            "potential_masked_rows":sum(c["scores"]["tokens"] for c in retained) if len(retained)>1 else 0}


def summarize(rows):
    def ratio(n,d):
        return {"numerator":n,"denominator":d,"value":n/d if d else None}
    selected=[r for r in rows if r["selected"] is not None]
    correct=sum(r["selected"] in r["accepted"] for r in selected)
    return {"candidate_recall":ratio(sum(bool(set(r["retained"])&set(r["accepted"])) for r in rows),len(rows)),
            "coverage":ratio(len(selected),len(rows)),"selective_accuracy":ratio(correct,len(selected)),
            "span_success":ratio(correct,len(rows)),
            "retained_candidates":sum(len(r["retained"]) for r in rows),
            "singleton_count":sum(len(r["retained"])==1 for r in rows),
            "empty_count":sum(not r["retained"] for r in rows),
            "potential_masked_rows":sum(r["potential_masked_rows"] for r in rows),
            "worsened_vs_pll":sum(r["baseline"] in r["accepted"] and r["selected"] not in r["accepted"] for r in rows),
            "improved_vs_pll":sum(r["baseline"] not in r["accepted"] and r["selected"] in r["accepted"] for r in rows)}


def feature_metrics(rows):
    def ratio(n,d):
        return {"numerator":n,"denominator":d,"value":n/d if d else None}
    result={}
    for key in ("case","gender","animacy"):
        # Annotated features only. Animacy matters for this grammar
        # exclusively in accusative; null is not a gold class.
        gold=[r for r in rows if r["gold_features"].get(key) is not None and
              (key!="animacy" or r["gold_features"]["case"]=="acc")]
        predicted=[r for r in gold if r["prediction"]["features"][key] is not None]
        correct=sum(r["prediction"]["features"][key]==r["gold_features"][key] for r in predicted)
        result[key]={"coverage":ratio(len(predicted),len(gold)),
                     "accuracy_when_predicted":ratio(correct,len(predicted)),
                     "overall_success":ratio(correct,len(gold))}
    return result


def evaluate(adapter,records,archived,provenance):
    parsed={}
    seconds=0.
    for r in records:
        start=perf_counter()
        parsed[r["id"]]=adapter.parse(r["text"])
        seconds+=perf_counter()-start
    result={"parser_seconds":seconds,"parser":adapter.metadata,
            "token_traces":{k:[asdict(t) for t in v] for k,v in parsed.items()},
            "strategies":{}}
    for strategy in STRATEGIES:
        rows=[]
        for r in records:
            pred=predict_features(r["text"],r["start"],r["end"],parsed[r["id"]],strategy=strategy)
            a=archived[r["id"]]
            policies={p:select(a["candidates"],provenance[r["surface"]],pred["features"],p)
                      for p in POLICIES}
            if policies["unfiltered"]["selected"]!=a["selected"]["pll"]:
                raise ValueError("Unfiltered replay differs from archived PLL")
            rows.append({"id":r["id"],"text":r["text"],"prediction":pred,
                         "gold_features":r["features"],"accepted":r["accepted"],
                         "baseline":a["selected"]["pll"],"policies":policies})
        metrics={}
        for policy in POLICIES:
            filtered=[{**r,**r["policies"][policy]} for r in rows]
            groups=defaultdict(list)
            for r in filtered:
                groups[r["gold_features"]["case"]].append(r)
            metrics[policy]={"overall":summarize(filtered),
                             "by_case":{k:summarize(v) for k,v in sorted(groups.items())}}
        result["strategies"][strategy]={"feature_metrics":feature_metrics(rows),
              "statuses":dict(Counter(r["prediction"]["status"] for r in rows)),
              "selection_metrics":metrics,"records":rows}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backend",choices=("spacy","stanza"),required=True)
    p.add_argument("--spacy-model",default="uk_core_news_sm")
    p.add_argument("--stanza-dir")
    p.add_argument("--input",type=Path,default=ROOT/"data/cardinal-morph-dev.jsonl")
    p.add_argument("--scores",type=Path,default=ROOT/"outputs/cardinal-morph-ranking.json")
    p.add_argument("--audit",type=Path,default=ROOT/"outputs/cardinal-feature-audit.json")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    from run_tests import revision
    raw,scores_raw,audit_raw=(path.read_bytes() for path in (a.input,a.scores,a.audit))
    records,archived,provenance,digest=read_inputs(raw,scores_raw,audit_raw)
    start=perf_counter()
    adapter=SpacyAdapter(a.spacy_model) if a.backend=="spacy" else StanzaAdapter(a.stanza_dir)
    load=perf_counter()-start
    result={"scope":"PREDICTED_MORPHOLOGY_ORACLE_CLASS_DEV",
            "revision":revision(ROOT),"dataset_sha256":digest,
            "scores_sha256":hashlib.sha256(scores_raw).hexdigest(),
            "audit_sha256":hashlib.sha256(audit_raw).hexdigest(),
            "grammar_fingerprint":json.loads(audit_raw)["grammar_fingerprint"],
            "parser_load_seconds_including_metadata":load,
            **evaluate(adapter,records,archived,provenance)}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for strategy,v in result["strategies"].items():
        print(strategy,json.dumps(v["feature_metrics"],ensure_ascii=False))
        for policy,m in v["selection_metrics"].items():
            print(policy,json.dumps(m["overall"],ensure_ascii=False))
    print(a.output)


if __name__=="__main__":
    main()
