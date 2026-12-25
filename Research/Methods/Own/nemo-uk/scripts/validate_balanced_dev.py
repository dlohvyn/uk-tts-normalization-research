"""M05C balanced Core DEV integrity; no inference or gold mutation."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

from validate_protection_dev import ROOT, read, canonical, expected_outputs
from validate_core_dev import exposure_conflicts
from generate_context_dev import generate
from generate_context_dev_v02 import generate as generate_v02
from audit_core_coverage import CLASSES

DATA=ROOT/"data/core-balanced-dev-v01.jsonl"
SPLITS=("calibration","validation")
HISTORICAL=("arch04-dev.jsonl","lm-dev.jsonl","cardinal-morph-dev.jsonl",
            "core-context-dev-v01.jsonl","protection-context-dev-v01.jsonl")


def audit(rows,historical):
    conflicts=exposure_conflicts(rows,historical)
    if conflicts:
        raise ValueError("Exact exposure conflicts: "+json.dumps(conflicts,ensure_ascii=False))
    ids=set()
    families=defaultdict(list)
    quotas=Counter()
    actions=Counter()
    surfaces=defaultdict(set)
    skeletons=defaultdict(list)
    for row in rows:
        if row["id"] in ids or row["policy_id"]!="core_balanced_v01_draft":
            raise ValueError("Duplicate ID or wrong policy: "+row["id"])
        ids.add(row["id"])
        kind,split=row["primary_class"],row["split"]
        if kind not in CLASSES or split not in SPLITS or row["review_status"] not in ("provisional","reviewed"):
            raise ValueError("Invalid class, split or review status")
        if row["format_locale"] not in ("uk-UA","en-US","en-GB"):
            raise ValueError("Invalid locale")
        if row["group"]!="balanced_"+kind.lower() or len(row["targets"])!=1:
            raise ValueError("Invalid group or target count")
        t=row["targets"][0]
        if t["semantic_class"]!=kind or t["action"] not in ("NORMALIZE","KEEP"):
            raise ValueError("Wrong class/action")
        if expected_outputs(row)!=set(row["accepted_outputs"]):
            raise ValueError("Invalid output reconstruction: "+row["id"])
        if t["action"]=="KEEP" and t.get("protection_reason")!="caller_lock":
            raise ValueError("Expected explicit caller lock")
        locks=[{k:t[k] for k in ("start","end","surface")} | {"reason":"caller_lock"}] if t["action"]=="KEEP" else []
        if row.get("protection_input",[])!=locks:
            raise ValueError("Caller lock metadata mismatch")
        if row["variant"]!=("guard" if locks else "normalization"):
            raise ValueError("Variant/action mismatch")
        if t["action"]=="NORMALIZE" and kind=="DIGIT" and any(a.get("interpretation")!="DIGIT_BY_DIGIT" for a in t["accepted"]):
            raise ValueError("DIGIT interpretation missing")
        families[row["family"]].append(row)
        quotas[kind,split]+=1
        actions[kind,split,t["action"]]+=1
        surfaces[split].add(t["surface"])
        skeleton=canonical(row["text"][:t["start"]]+" <TARGET> "+row["text"][t["end"]:])
        skeletons[skeleton].append(row)
    for family,items in families.items():
        if len(items)!=2 or len({(r["primary_class"],r["split"]) for r in items})!=1:
            raise ValueError("Broken family: "+family)
    for kind in CLASSES:
        for split in SPLITS:
            if quotas[kind,split]!=8 or actions[kind,split,"NORMALIZE"]!=7 or actions[kind,split,"KEEP"]!=1:
                raise ValueError("Quota mismatch: "+kind+"/"+split)
    if len(rows)!=208 or len(families)!=104:
        raise ValueError("Expected 208 records, 104 families")
    warnings=[{"skeleton":s,"ids":[r["id"] for r in items]} for s,items in skeletons.items()
              if len({r["split"] for r in items})>1]
    return {"records":len(rows),"families":len(families),"historical_rows_checked":len(historical),
            "classes":{c:{s:{"records":quotas[c,s],"normalize":actions[c,s,"NORMALIZE"],"keep":actions[c,s,"KEEP"]}
                          for s in SPLITS} for c in CLASSES},
            "actions":dict(Counter(t["action"] for r in rows for t in r["targets"])),
            "locales":dict(Counter(r["format_locale"] for r in rows)),
            "review_status":dict(Counter(r["review_status"] for r in rows)),
            "cross_split_surface_overlap":sorted(surfaces["calibration"]&surfaces["validation"]),
            "cross_split_masked_skeleton_warnings":warnings,
            "limitations":"Exact text against supplied history and identical masked skeleton warnings within supplement, not full semantic or external corpus exposure screening."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--historical",action="append",type=Path,default=[])
    p.add_argument("--regression-csv",type=Path)
    p.add_argument("--output",type=Path,default=ROOT/"outputs/core-balanced-dev-audit.json")
    a=p.parse_args()
    a.output.unlink(missing_ok=True)
    paths=[ROOT/"data"/n for n in HISTORICAL]+a.historical
    history=[r for path in paths for r in read(path)]+generate()+generate_v02()
    if a.regression_csv:
        with a.regression_csv.open(encoding="utf-8",newline="") as f:
            history.extend({"id":r["test_id"],"text":r["input"],"source":"regression_csv"} for r in csv.DictReader(f))
    result=audit(read(DATA),history)
    result.update({"scope":"PROVISIONAL_BALANCED_DEV_INTEGRITY",
                   "dataset_sha256":hashlib.sha256(DATA.read_bytes()).hexdigest(),
                   "historical_files":[str(p) for p in paths],
                   "historical_generators":["v0.1","v0.2"],
                   "regression_csv":str(a.regression_csv) if a.regression_csv else None,
                   "regression_csv_sha256":hashlib.sha256(a.regression_csv.read_bytes()).hexdigest() if a.regression_csv else None})
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
