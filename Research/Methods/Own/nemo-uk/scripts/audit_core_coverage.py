"""M05A: correlate methodology slices with current regression and DEV evidence.

A passing reference is NOT complete linguistic coverage. Preserve the
historical matrix; report stale/missing/ambiguous references explicitly.
No model inference, annotation edits or automatic status promotion.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
CLASSES=("CARDINAL","ORDINAL","DECIMAL","FRACTION","DIGIT","MONEY","MEASURE",
         "DATE","TIME","DURATION","ABBREVIATION","LETTERS","SYMBOL")


def load_matrix(path):
    with path.open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    if (len(rows)!=192 or len({r["audit_id"] for r in rows})!=192
            or {r["class"] for r in rows}!=set(CLASSES)
            or any(r["status"] not in {"R","P","M","C"} for r in rows)):
        raise ValueError("Unexpected historical coverage matrix")
    return rows


def references(value):
    """Resolve module-qualified groups and uniquely named bare test functions."""
    for group in value.split(";"):
        group=group.strip()
        if not group or group=="-":
            continue
        negative="(negative)" in group
        group=group.replace("(negative)","").strip()
        module,sep,functions=group.partition(":")
        if sep:
            for fn in functions.split(","):
                yield "test_"+module.removeprefix("test_"),fn.strip(),negative
        elif module.startswith("test_"):
            yield None,module,negative
        else:
            yield "test_"+module,None,negative


def read_junit(path):
    root=ET.parse(path).getroot()
    cases=[]
    for node in root.iter("testcase"):
        module=node.get("classname","").split(".")[-1]
        name=node.get("name","").split("[",1)[0]
        status=next((s for s in ("error","failure","skipped") if node.find(s) is not None),"passed")
        cases.append({"module":module,"function":name,"status":status})
    if not cases:
        raise ValueError("Empty JUnit report")
    return cases


def resolve_reference(module,function,negative,cases):
    matches=[c for c in cases if (module is None or c["module"]==module)
             and (function is None or c["function"]==function)]
    modules=sorted({c["module"] for c in matches})
    counts=Counter(c["status"] for c in matches)
    if not matches:
        status="unmatched"
    elif module is None and len(modules)>1:
        status="ambiguous"
    elif counts.get("failure") or counts.get("error"):
        status="nonpassing"
    elif counts.get("skipped"):
        status="incomplete"
    else:
        status="passed_reference"
    return {"module":module,"function":function,"negative_control":negative,
            "status":status,"matched_modules":modules,"cases":dict(counts)}


def summarize_dev(report,strategy):
    if report.get("split")!="calibration" or report.get("provisional") is not True:
        raise ValueError("Expected provisional calibration diagnostic")
    entry=report["strategies"][strategy]
    counts={c:Counter(normalizable=0,correct=0,raw_candidate=0,final_candidate=0) for c in CLASSES}
    for row in entry["records"]:
        for t in row["targets"]:
            if t["action"]!="NORMALIZE":
                continue
            c=t["class"]
            if c not in counts:
                raise ValueError("Unexpected normalizable class outside Core")
            counts[c]["normalizable"]+=1
            counts[c]["correct"]+=int(t["correct"])
            counts[c]["raw_candidate"]+=int(t["candidate_available"])
            counts[c]["final_candidate"]+=int(t["final_candidate_available"])
    if sum(c["normalizable"] for c in counts.values())!=entry["metrics"]["normalizable_span_success"]["denominator"]:
        raise ValueError("Target count disagrees with metrics")
    if sum(c["correct"] for c in counts.values())!=entry["metrics"]["normalizable_span_success"]["numerator"]:
        raise ValueError("Correct count disagrees with metrics")
    return {"revision":report["revision"],"strategy":strategy,"dataset_hashes":report["dataset_hashes"],
            "classes":{c:{**v,"accuracy":v["correct"]/v["normalizable"] if v["normalizable"] else None}
                       for c,v in counts.items()},
            "records":len(entry["records"]),"provisional":True}


def audit(rows,cases,root=ROOT):
    results=[]
    groups=defaultdict(list)
    for row in rows:
        refs=[resolve_reference(*r,cases) for r in references(row["regression_reference"])]
        paths=[s.strip() for s in row["primary_grammar"].split(";") if s.strip() and s.strip()!="-"]
        missing=[s for s in paths if not (root/s).is_file()]
        item={**row,"references":refs,"missing_grammar_paths":missing}
        results.append(item)
        groups[row["class"]].append(item)
    def summary(items):
        return {"slices":len(items),"historical_statuses":dict(Counter(r["status"] for r in items)),
                "all_references_pass":sum(bool(r["references"]) and all(v["status"]=="passed_reference" for v in r["references"]) for r in items),
                "no_reference":sum(not r["references"] for r in items),
                "reference_issues":sum(any(v["status"]!="passed_reference" for v in r["references"]) for r in items),
                "missing_grammar_paths":sum(bool(r["missing_grammar_paths"]) for r in items)}
    return {"summary":summary(results),"classes":{c:summary(groups[c]) for c in CLASSES},"slices":results}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--junit",type=Path,required=True)
    p.add_argument("--dev-report",type=Path,required=True)
    p.add_argument("--strategy",default="hybrid_hard_composition")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/core-coverage-audit.json")
    a=p.parse_args()
    matrix=ROOT/"docs/CORE-COVERAGE.csv"
    cases=read_junit(a.junit)
    result=audit(load_matrix(matrix),cases)
    result.update({"scope":"M05A_REGRESSION_TRACEABILITY_NOT_LINGUISTIC_COVERAGE",
        "junit_cases":dict(Counter(c["status"] for c in cases)),
        "contextual_dev":summarize_dev(json.loads(a.dev_report.read_text(encoding="utf-8")),a.strategy),
        "input_sha256":{k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in
                        (("matrix",matrix),("junit",a.junit),("dev_report",a.dev_report))},
        "limitations":["Passing references may test only a subset or a negative control.",
                       "JUnit alone does not establish full-suite scope or matching revision; supply the Markdown report.",
                       "Historical status labels unchanged; no independent TEST or linguistic certification.",
                       "No contextual accuracy estimate for classes with zero normalizable targets."]})
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="slices"},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
