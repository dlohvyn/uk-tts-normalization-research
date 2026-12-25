"""Validate protection DEV integrity; never derive gold from engine output."""
import argparse
from collections import Counter, defaultdict
import hashlib
import itertools
import json
from pathlib import Path
import unicodedata

ROOT=Path(__file__).resolve().parents[1]
REASONS={"opaque_identifier","opaque_electronic","caller_lock","invalid_value",
         "unsupported_scope","underdetermined"}


def canonical(text):
    return " ".join(unicodedata.normalize("NFC",text).casefold().split())


def read(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def expected_outputs(row):
    text=row["text"]
    variants=[]
    cursor=0
    for t in row["targets"]:
        start,end=t["start"],t["end"]
        if not 0<=cursor<=start<end<=len(text) or text[start:end]!=t["surface"]:
            raise ValueError(f"{row['id']}: incorrect span or overlap")
        variants.append([text[cursor:start]])
        action=t["action"]
        if action=="NORMALIZE":
            if t.get("preserve") or t.get("protection_reason") or not t.get("accepted"):
                raise ValueError("Invalid normalization target")
            if any(x["class"]!=t["semantic_class"] or not x["text"] for x in t["accepted"]):
                raise ValueError("Invalid accepted reading")
            dual=t.get("preserve_terminal_dot",False)
            if type(dual) is not bool or (dual and (t["semantic_class"]!="MONEY" or
                    not t["surface"].endswith(".") or text[end:].strip()
                    or any(x["text"].endswith(".") for x in t["accepted"]))):
                raise ValueError("Invalid dual-use terminal dot")
            variants.append([x["text"]+("." if dual else "") for x in t["accepted"]])
        elif action in ("KEEP","DEFER"):
            if t.get("preserve_terminal_dot"):
                raise ValueError("Dual-dot realization applies only to NORMALIZE")
            reason=t.get("protection_reason")
            if not t.get("preserve") or t.get("accepted") or reason not in REASONS or not t.get("evidence"):
                raise ValueError("Invalid preservation target")
            if (action=="DEFER")!=(reason in {"unsupported_scope","underdetermined"}):
                raise ValueError("Action/reason mismatch")
            variants.append([t["surface"]])
        else:
            raise ValueError("Unknown action")
        cursor=end
    variants.append([text[cursor:]])
    total=1
    for v in variants:
        total*=len(v)
    if total>256:
        raise ValueError("Too many output combinations")
    return {"".join(v) for v in itertools.product(*variants)}


def validate(rows, historical):
    ids=set()
    texts=set()
    history={canonical(r["text"]) for r in historical}
    families=defaultdict(list)
    reasons=Counter()
    actions=Counter()
    splits=Counter()
    surfaces=defaultdict(set)
    for r in rows:
        key=canonical(r["text"])
        if r["id"] in ids or key in texts or key in history:
            raise ValueError(f"Duplicate or exposed text: {r['id']}")
        ids.add(r["id"])
        texts.add(key)
        if r["split"] not in ("calibration","validation") or r["review_status"] not in ("provisional","reviewed"):
            raise ValueError("Invalid split/review status")
        if r["policy_id"]!="protected_written_v1_draft":
            raise ValueError("Unexpected policy")
        if set(r["accepted_outputs"])!=expected_outputs(r):
            raise ValueError(f"{r['id']}: inconsistent outputs")
        locks=[{k:t[k] for k in ("start","end","surface")} | {"reason":"caller_lock"}
               for t in r["targets"] if t.get("protection_reason")=="caller_lock"]
        if r.get("protection_input",[])!=locks:
            raise ValueError("Explicit protection input mismatch")
        families[r["family"]].append(r)
        splits[r["split"]]+=1
        for t in r["targets"]:
            actions[t["action"]]+=1
            if "protection_reason" in t:
                reasons[t["protection_reason"]]+=1
            surfaces[r["split"]].add(t["surface"])
    for key,items in families.items():
        if len(items)!=2 or len({r["split"] for r in items})!=1 or {r["variant"] for r in items}!={"guard","control"}:
            raise ValueError(f"Broken or split contrast family: {key}")
    if not rows or splits["calibration"]!=splits["validation"]:
        raise ValueError("Expected balanced nonempty splits")
    return {"records":len(rows),"splits":dict(splits),"families":len(families),
            "actions":dict(actions),"protection_reasons":dict(reasons),
            "exact_surface_overlap":sorted(surfaces["calibration"]&surfaces["validation"]),
            "historical_rows_checked":len(historical),
            "review_status":dict(Counter(r["review_status"] for r in rows)),
            "mixed_action_records":sum(len({t["action"] for t in r["targets"]})>1 for r in rows)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,default=ROOT/"data/protection-context-dev-v01.jsonl")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/protection-dev-audit.json")
    p.add_argument("--historical",type=Path,action="append",default=[])
    a=p.parse_args()
    paths=[ROOT/"data"/n for n in ("arch04-dev.jsonl","lm-dev.jsonl","cardinal-morph-dev.jsonl")]+a.historical
    historical=[r for path in paths for r in read(path)]
    from generate_context_dev import generate
    from generate_context_dev_v02 import generate as generate_v02
    historical+=generate()+generate_v02()
    rows=read(a.input)
    result=validate(rows,historical)
    result.update({"scope":"PROVISIONAL_ANNOTATION_INTEGRITY_NOT_LINGUISTIC_REVIEW",
                   "dataset_sha256":hashlib.sha256(a.input.read_bytes()).hexdigest(),
                   "historical_files":[str(p) for p in paths],
                   "generated_historical_fixtures":["context-dev-v0.1","context-dev-v0.2"],
                   "limitations":"Exact canonical text check only; not semantic or corpus-wide exposure screening."})
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
