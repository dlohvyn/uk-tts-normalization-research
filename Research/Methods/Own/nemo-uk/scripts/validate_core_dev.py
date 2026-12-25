"""Audit both draft contextual DEV sets. No model inference or gold mutation."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from validate_protection_dev import read,validate,expected_outputs,canonical
from generate_context_dev import ROOT,generate
from generate_context_dev_v02 import generate as generate_v02

GROUPS={"cardinal_morphology":72,"cardinal_digit":24,"temporal_ambiguity":24,
        "compound_boundary":12,"multiple_spans":12}
CLASSES={"CARDINAL","ORDINAL","DECIMAL","FRACTION","DIGIT","MONEY","MEASURE",
         "DATE","TIME","DURATION","ABBREVIATION","LETTERS","SYMBOL",
         "IDENTIFIER","ELECTRONIC","TELEPHONE","ADDRESS"}


def exposure_conflicts(rows, historical):
    """Collect all exact text conflicts before fail-closed validation."""
    index=defaultdict(list)
    for record in historical:
        index[canonical(record["text"])].append({
            "id":record.get("id"),"source":record.get("source"),
            "split":record.get("split")})
    conflicts=[]
    seen={}
    for record in rows:
        key=canonical(record["text"])
        matches=index.get(key,[])
        if matches or key in seen:
            conflicts.append({"id":record["id"],"text":record["text"],
                "historical_matches":matches,"draft_duplicate_of":seen.get(key)})
        seen[key]=record["id"]
    return conflicts


def audit_context(rows, historical):
    history={canonical(r["text"]) for r in historical}
    seen=set()
    ids=set()
    families=defaultdict(set)
    groups=Counter()
    partitions=Counter()
    actions=Counter()
    cases=Counter()
    surfaces=defaultdict(set)
    for r in rows:
        key=canonical(r["text"])
        if key in seen or key in history or r["id"] in ids:
            raise ValueError(f"Duplicate or exposed text: {r['id']}")
        seen.add(key); ids.add(r["id"])
        if r["policy_id"]!="core_context_v01_draft" or r["review_status"] not in {"provisional","reviewed"}:
            raise ValueError("Unexpected draft policy or status")
        if r["split"] not in {"calibration","validation"} or r["group"] not in GROUPS:
            raise ValueError("Unknown group or split")
        families[r["family"]].add(r["split"])
        groups[r["group"]]+=1
        partitions[(r["split"],r["group"])]+=1
        if expected_outputs(r)!=set(r["accepted_outputs"]):
            raise ValueError(f"Output reconstruction mismatch: {r['id']}")
        for t in r["targets"]:
            if t["semantic_class"] is not None and t["semantic_class"] not in CLASSES:
                raise ValueError("Unknown class")
            actions[t["action"]]+=1
            surfaces[r["split"]].add(t["surface"])
            if r["group"]=="cardinal_morphology":
                f=t["features"]
                if f["case"] not in {"nom","gen","dat","acc","ins","loc"}:
                    raise ValueError("Unknown case")
                if f["gender"] not in {None,"m","f","n"} or f["animacy"] not in {None,"animate","inanimate"}:
                    raise ValueError("Unknown feature")
                cases[(r["split"],f["case"])]+=1
    if groups!=GROUPS or any(len(v)!=1 for v in families.values()):
        raise ValueError("Group counts or split family isolation failed")
    if any(partitions[(s,g)]!=n//2 for s in ("calibration","validation") for g,n in GROUPS.items()):
        raise ValueError("Unbalanced groups")
    if any(cases[(s,c)]!=6 for s in ("calibration","validation") for c in ("nom","gen","dat","acc","ins","loc")):
        raise ValueError("Unbalanced morphology cases")
    return {"records":len(rows),"groups":dict(groups),"actions":dict(actions),
            "families":len(families),"partitions":{"/".join(k):v for k,v in partitions.items()},
            "cases":{"/".join(k):v for k,v in cases.items()},
            "cross_split_surface_overlap":sorted(surfaces["calibration"]&surfaces["validation"]),
            "historical_rows_checked":len(historical),"review_status":dict(Counter(r["review_status"] for r in rows))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--historical",action="append",type=Path,default=[])
    p.add_argument("--output",type=Path,default=ROOT/"outputs/core-dev-audit.json")
    a=p.parse_args()
    paths=[ROOT/"data"/n for n in ("arch04-dev.jsonl","lm-dev.jsonl","cardinal-morph-dev.jsonl")]+a.historical
    historical=[r for path in paths for r in read(path)]+generate()+generate_v02()
    protection_path=ROOT/"data/protection-context-dev-v01.jsonl"
    context_path=ROOT/"data/core-context-dev-v01.jsonl"
    prot,ctx=read(protection_path),read(context_path)
    conflicts=exposure_conflicts(prot+ctx,historical)
    if conflicts:
        # Report every collision in one run, but never publish a PASS audit.
        failure=a.output.with_name(a.output.stem+"-conflicts.json")
        failure.parent.mkdir(parents=True,exist_ok=True)
        failure.write_text(json.dumps({"scope":"FAILED_EXACT_EXPOSURE_CHECK",
            "conflicts":conflicts},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        a.output.unlink(missing_ok=True)
        p.error(f"{len(conflicts)} duplicate/exposed draft records; see {failure}")
    report={"scope":"DRAFT_DEV_INTEGRITY_NOT_LINGUISTIC_APPROVAL",
            "protection":validate(prot,historical),
            "contextual":audit_context(ctx,historical+prot),
            "files":{path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in (protection_path,context_path)},
            "historical_files":[str(path) for path in paths],
            "generated_historical":["v0.1","v0.2"],
            "limitations":"Exact canonical text only, declared family isolation, no external exposure ledger or linguistic review."}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
