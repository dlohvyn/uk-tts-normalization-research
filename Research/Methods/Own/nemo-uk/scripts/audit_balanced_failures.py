"""Audit a fixed balanced calibration report without inference or gold mutation."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from audit_core_coverage import CLASSES
from validate_balanced_dev import DATA, ROOT
from validate_protection_dev import read


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def issue_type(t):
    if t["action"]!="NORMALIZE":
        return None if t["preserved"] else "preservation_failure"
    if t["correct"]:
        return None
    if not t["final_candidate_available"]:
        return "candidate_gap"
    if not t["effective_boundary"]:
        return "boundary_gap_with_candidate"
    if t["selected"] is None:
        return "available_without_exact_selection"
    return "available_incorrect_selection"


def audit(report, dataset, baseline="rules", strategy="hybrid_hard_composition"):
    if report.get("dataset")!="balanced" or report.get("split")!="calibration":
        raise ValueError("Expected balanced calibration report")
    gold={r["id"]:r for r in dataset if r["split"]=="calibration"}
    if len(gold)!=104:
        raise ValueError("Expected 104 calibration records")
    strategies=report["strategies"]
    a,b=strategies[baseline],strategies[strategy]
    def index(entry):
        rows=entry["records"]
        out={r["id"]:r for r in rows}
        if len(out)!=len(rows) or set(out)!=set(gold):
            raise ValueError("Report record inventory mismatch")
        for k,r in out.items():
            source=gold[k]
            if (r["input"]!=source["text"] or r["expected"]!=source["accepted_outputs"]
                    or len(r["targets"])!=1):
                raise ValueError("Report/source mismatch: "+k)
            t=r["targets"][0]
            g=source["targets"][0]
            if any(t[f]!=g[f] for f in ("start","end","surface","action")) or t["class"]!=g["semantic_class"]:
                raise ValueError("Report target mismatch: "+k)
            if bool(r["exact_sentence"])!=(r["output"] in source["accepted_outputs"]):
                raise ValueError("Exact sentence metric mismatch: "+k)
        return out
    old,new=index(a),index(b)
    counts=Counter()
    groups={c:Counter(normalizable=0,correct=0) for c in CLASSES}
    failures=[]
    changes=Counter()
    for k,r in new.items():
        t=r["targets"][0]
        prev=old[k]
        kind=t["class"]
        if t["action"]=="NORMALIZE":
            groups[kind]["normalizable"]+=1
            groups[kind]["correct"]+=int(t["correct"])
            if t["correct"] and not prev["targets"][0]["correct"]:
                changes["span_improvements"]+=1
            elif prev["targets"][0]["correct"] and not t["correct"]:
                changes["span_regressions"]+=1
        if r["exact_sentence"] and not prev["exact_sentence"]:
            changes["sentence_improvements"]+=1
        elif prev["exact_sentence"] and not r["exact_sentence"]:
            changes["sentence_regressions"]+=1
        issue=issue_type(t)
        if issue:
            counts[issue]+=1
            groups[kind][issue]+=1
        if issue or not r["exact_sentence"]:
            failures.append({"id":k,"class":kind,"issue":issue,
                "input":r["input"],"output":r["output"],"expected":r["expected"],
                "target":t,"extra_edits":r["extra_edits"],
                "exact_sentence":r["exact_sentence"],
                "surface_only_success":bool(issue and r["exact_sentence"])})
    total=sum(v["normalizable"] for v in groups.values())
    correct=sum(v["correct"] for v in groups.values())
    expected=b["metrics"]["normalizable_span_success"]
    if (correct,total)!=(expected["numerator"],expected["denominator"]):
        raise ValueError("Aggregate metric mismatch")
    return {"scope":"FIXED_CALIBRATION_FAILURE_TRIAGE_NOT_GOLD_REVIEW",
        "revision":report["revision"],"provisional":report["provisional"],
        "baseline":baseline,"strategy":strategy,"counts":dict(counts),
        "changes":{k:changes[k] for k in ("span_improvements","span_regressions","sentence_improvements","sentence_regressions")},
        "classes":{c:dict(v) for c,v in groups.items()},
        "failure_records":failures,
        "limitations":"Mechanical classification of failures; review accepted readings, taxonomy and boundaries independently. No validation inference."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path,default=ROOT/"outputs/core-dev-balanced-calibration-evaluation.json")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/core-balanced-failure-audit.json")
    a=p.parse_args()
    report=json.loads(a.report.read_text(encoding="utf-8"))
    if report["dataset_hashes"].get(DATA.name)!=digest(DATA):
        p.error("Report dataset hash does not match current balanced DEV")
    result=audit(report,read(DATA))
    result["report_sha256"]=digest(a.report)
    result["dataset_sha256"]=digest(DATA)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="failure_records"},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
