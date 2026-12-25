"""Oracle CARDINAL verbalization ranking: measure candidate recall vs selection.

No training, no semantic prediction, no runtime policy changes. Gold span
and class supplied to existing grammar probe; features only stratify metrics.
"""
import argparse
from collections import defaultdict
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
from generate_context_dev import ROOT
from mlm_resolver import LocalMLM, MODES


def validate_records(rows):
    if not rows or len({r["id"] for r in rows})!=len(rows):
        raise ValueError("Empty or duplicate record IDs")
    for r in rows:
        if (r["class"]!="CARDINAL" or not 0<=r["start"]<r["end"]<=len(r["text"])
                or r["text"][r["start"]:r["end"]]!=r["surface"]
                or not r["accepted"] or len(set(r["accepted"]))!=len(r["accepted"])):
            raise ValueError("Invalid CARDINAL fixture record")
    return rows


def winner(rows, mode):
    if not rows:
        return None
    scores = [(r["text"], -r["cost"] if mode=="wfst" else r["scores"][mode]) for r in rows]
    if any(not math.isfinite(s) for _,s in scores):
        raise ValueError("Nonfinite ranking score")
    best=max(s for _,s in scores)
    tied={t for t,s in scores if best-s<=1e-6}
    return next(iter(tied)) if len(tied)==1 else None


def rank_record(record, candidates, scorer):
    # Candidate text and local WFST cost from one class relation only.
    # Do not use gold grammatical features or expected text in selection.
    unique={}
    for c in candidates:
        unique[c.text]=min(unique.get(c.text,float("inf")),c.cost)
    rows=[]
    a,b=record["start"],record["end"]
    for text,cost in sorted(unique.items(),key=lambda x:(x[1],x[0])):
        sentence=record["text"][:a]+text+record["text"][b:]
        rows.append({"text":text,"cost":cost,"scores":None,"sentence":sentence})
    selected={"wfst":winner(rows,"wfst")}
    error=None
    try:
        for row in rows:
            row["scores"]=asdict(scorer.score(row["sentence"],a,a+len(row["text"])))
        selected.update({m:winner(rows,m) for m in MODES})
    except ValueError as exc:
        # A rejected option invalidates the full scoring comparison.
        error=str(exc)
        selected.update({m:None for m in MODES})
    accepted=set(record["accepted"])
    return {"id":record["id"],"case":record["features"]["case"],
            "source":record["text"],"surface":record["surface"],"accepted":record["accepted"],
            "candidate_recall":bool(accepted & set(unique)),
            "candidate_count":len(rows),"candidates":rows,"selected":selected,"scoring_error":error}


def summarize(rows):
    def ratio(n,d):
        return {"numerator":n,"denominator":d,"value":n/d if d else None}
    reachable=[r for r in rows if r["candidate_recall"]]
    out={"candidate_recall":ratio(len(reachable),len(rows)),"modes":{}}
    for mode in ("wfst",*MODES):
        selected=[r for r in rows if r["selected"][mode] is not None]
        correct=sum(r["selected"][mode] in r["accepted"] for r in selected)
        out["modes"][mode]={
            "coverage":ratio(len(selected),len(rows)),
            "selective_accuracy":ratio(correct,len(selected)),
            "conditional_success":ratio(sum(r["selected"][mode] in r["accepted"] for r in reachable),len(reachable)),
            "span_success":ratio(correct,len(rows))}
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,default=ROOT/"data/cardinal-morph-dev.jsonl")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/cardinal-morph-ranking.json")
    p.add_argument("--model",default="ukr-models/xlm-roberta-base-uk")
    p.add_argument("--model-revision",default="e68ebff4c43f1a9db1027f728508a984b34dd224")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--batch-size",type=int,default=8)
    p.add_argument("--local-files-only",action="store_true")
    p.add_argument("--cache-dir")
    a=p.parse_args()
    from nemo_text_processing.text_normalization.uk.class_routed import probe_span
    from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
    from run_tests import revision,package_version
    raw=a.input.read_bytes()
    records=validate_records([json.loads(l) for l in raw.decode().splitlines() if l.strip()])
    scorer=LocalMLM(a.model,revision=a.model_revision,device=a.device,
                    batch_size=a.batch_size,local_files_only=a.local_files_only)
    results=[]
    grammar_seconds=scoring_seconds=0.
    for r in records:
        t=perf_counter()
        hypotheses=probe_span(r["text"],r["start"],r["end"],["cardinal"],
                              max_candidates=32,cache_dir=a.cache_dir)
        candidates=tuple(c for h in hypotheses for c in h.candidates)
        grammar_seconds+=perf_counter()-t
        t=perf_counter()
        result=rank_record(r,candidates,scorer)
        scoring_seconds+=perf_counter()-t
        result["candidate_limit_reached"]=any(len(h.candidates)>=32 for h in hypotheses)
        results.append(result)
    groups=defaultdict(list)
    for r in results:
        groups[r["case"]].append(r)
    report={"scope":"ORACLE_CARDINAL_PROVISIONAL_DEV","revision":revision(ROOT),
            "grammar_fingerprint":fingerprint(),"dataset_sha256":hashlib.sha256(raw).hexdigest(),
            "model":a.model,"model_revision":scorer.revision,"device":scorer.device,
            "torch":package_version("torch"),"transformers":package_version("transformers"),
            "batch_size":a.batch_size,"load_seconds":scorer.load_seconds,
            "grammar_seconds":grammar_seconds,"scoring_seconds":scoring_seconds,
            "forward_batches":scorer.forward_batches,"masked_rows":scorer.masked_rows,
            "overall":summarize(results),"by_case":{k:summarize(v) for k,v in sorted(groups.items())},
            "records":results}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report["overall"],ensure_ascii=False,indent=2))
    print(a.output)


if __name__=="__main__":
    main()
