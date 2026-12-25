"""M05D: audit and optionally authorize a frozen v0.2 DEV protocol.

Never evaluate validation here. Existing draft files and historical
reports remain immutable. Explicit authorization is not independent
human linguistic certification.
"""
import argparse
from collections import Counter,defaultdict
import csv
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess

from validate_protection_dev import ROOT,read,validate,canonical,expected_outputs
from validate_core_dev import audit_context,exposure_conflicts
from validate_balanced_dev import audit as audit_balanced
from generate_context_dev import generate
from generate_context_dev_v02 import generate as generate_v02
from run_tests import package_version

NAMES=("core-context-dev","protection-context-dev","core-balanced-dev")
FILES=tuple(ROOT/"data"/(n+"-v02.jsonl") for n in NAMES)
REVIEW=ROOT/"data/core-dev-v02-review.json"
HISTORICAL=("arch04-dev.jsonl","lm-dev.jsonl","cardinal-morph-dev.jsonl")
CONFIGS=("rules","hybrid_hard_lex")
PACKAGES=("pynini","nemo-text-processing","numpy","torch","transformers","sentencepiece",
          "protobuf","spacy","uk-core-news-sm","uk-tn-runtime")
RUNTIME_BASE="71db8d6b59449a87254167f0d2ff3abab8c99e71"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(["git","-C",str(ROOT),*args],text=True).strip()


def audit_candidate(regression_csv,extra_historical=()):
    sets=[read(p) for p in FILES]
    originals=[read(ROOT/"data"/(n+"-v01.jsonl")) for n in NAMES]
    ledger=json.loads(REVIEW.read_text(encoding="utf-8"))
    old={r["id"]:r for rows in originals for r in rows}
    new={r["id"]:r for rows in sets for r in rows}
    if len(old)!=400 or len(new)!=400 or sum(map(len,sets))!=400 or set(old)!=set(new):
        raise ValueError("Unexpected source inventory")
    if Counter(r["split"] for r in new.values())!={"calibration":200,"validation":200}:
        raise ValueError("Unexpected partition counts")
    changes={}
    for k,before in old.items():
        after=new[k]
        if any(before.get(f)!=after.get(f) for f in set(before)|set(after)
               if f not in ("targets","accepted_outputs")):
            raise ValueError("Unexpected source/metadata change: "+k)
        if any(before[f]!=after[f] for f in ("targets","accepted_outputs")):
            changes[k]={"before":{f:before[f] for f in ("targets","accepted_outputs")},
                        "after":{f:after[f] for f in ("targets","accepted_outputs")}}
        if expected_outputs(after)!=set(after["accepted_outputs"]):
            raise ValueError("Invalid reconstruction: "+k)
        if after["review_status"]!="provisional":
            raise ValueError("Candidate must retain honest provisional source status")
        if [t["action"] for t in before["targets"]]!=[t["action"] for t in after["targets"]]:
            raise ValueError("Unexpected action change: "+k)
    declared={r["id"]:{k:r[k] for k in ("before","after")} for r in ledger["changes"]}
    if changes!=declared or len(changes)!=12:
        raise ValueError("Review ledger disagrees with candidate")
    paths=[ROOT/"data"/n for n in HISTORICAL]+list(extra_historical)
    history=[r for p in paths for r in read(p)]+generate()+generate_v02()
    with regression_csv.open(encoding="utf-8",newline="") as f:
        history.extend({"id":r["test_id"],"text":r["input"],"source":"regression_csv"} for r in csv.DictReader(f))
    conflicts=exposure_conflicts(list(new.values()),history)
    if conflicts:
        raise ValueError("Exact exposure conflicts: "+json.dumps(conflicts,ensure_ascii=False))
    ctx,prot,bal=sets
    summaries={"protection":validate(prot,history),
               "contextual":audit_context(ctx,history+prot),
               "balanced":audit_balanced(bal,history+prot+ctx)}
    skeletons=defaultdict(list)
    surfaces=defaultdict(set)
    for r in new.values():
        masked=r["text"]
        for t in reversed(r["targets"]):
            masked=masked[:t["start"]]+" <TARGET> "+masked[t["end"]:]
            surfaces[t["surface"]].add(r["split"])
        skeletons[canonical(masked)].append({"id":r["id"],"split":r["split"]})
    warnings=[{"skeleton":s,"records":items} for s,items in skeletons.items()
              if len({x["split"] for x in items})>1]
    return {"records":400,"splits":{"calibration":200,"validation":200},
            "actions":dict(Counter(t["action"] for r in new.values() for t in r["targets"])),
            "changed_records":len(changes),"historical_rows_checked":len(history),
            "exact_conflicts":0,"summaries":summaries,
            "cross_partition_masked_skeletons":warnings,
            "cross_partition_surface_overlap":sorted(s for s,v in surfaces.items() if len(v)>1),
            "dataset_hashes":{p.name:sha(p) for p in FILES},
            "original_hashes":{n+"-v01.jsonl":sha(ROOT/"data"/(n+"-v01.jsonl")) for n in NAMES},
            "review_sha256":sha(REVIEW),
            "historical_sha256":{str(p):sha(p) for p in paths},
            "regression_csv_sha256":sha(regression_csv),
            "limitations":["Exact exposure against supplied tracked/generated history and regression CSV only.",
                           "Shared masked skeletons/surfaces retained; no unseen-template or independent TEST claim.",
                           "AI-assisted review, not exhaustive variant inventory or independent human certification."]}


def tree_digest(root):
    h=hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix in (".py",".tsv"):
            rel=path.relative_to(root).as_posix()
            h.update(rel.encode()+b"\0"+path.read_bytes()+b"\0")
    return h.hexdigest()


def runtime_identity(semantic_head,device):
    if git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Tracked worktree changes; freeze requires clean revision")
    if git("diff","--name-only",RUNTIME_BASE,"HEAD","--","uk","runtime"):
        raise ValueError("Runtime differs from user-verified LEX checkpoint")
    import uk_tn_runtime
    from nemo_text_processing.text_normalization import uk
    from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
    from uk_tn_runtime.semantic_head import load,MODEL,MODEL_REV
    runtime_root=Path(uk_tn_runtime.__file__).resolve().parent
    grammar_root=Path(uk.__file__).resolve().parent
    runtime_hash=tree_digest(ROOT/"runtime/src/uk_tn_runtime")
    grammar_hash=tree_digest(ROOT/"uk")
    if runtime_hash!=tree_digest(runtime_root) or grammar_hash!=tree_digest(grammar_root):
        raise ValueError("Installed runtime or NeMo overlay differs from repository")
    head=load(str(semantic_head))
    return {"revision":git("rev-parse","HEAD"),"verified_runtime_base":RUNTIME_BASE,
            "runtime_sha256":runtime_hash,"grammar_sha256":grammar_hash,
            "grammar_fingerprint":fingerprint(),
            "semantic_head_sha256":sha(semantic_head),
            "semantic_training_sha256":head.metadata["training_sha256"],
            "model":MODEL,"model_revision":MODEL_REV,
            "device_request":device,"python":platform.python_version(),
            "platform":platform.system()+" "+platform.machine(),
            "packages":{n:package_version(n) for n in PACKAGES},
            "profile":"strict","strategies":list(CONFIGS),
            "local_files_only":True}


def verify_manifest(manifest,semantic_head,device):
    if (manifest.get("schema")!="core-dev-v02-freeze-1"
            or manifest.get("status")!="author_authorized"
            or manifest.get("authorization")!="AI-assisted review candidate approved by explicit local CLI flag"):
        raise ValueError("Expected authorized v0.2 freeze manifest")
    if manifest["identity"]!=runtime_identity(semantic_head,device):
        raise ValueError("Frozen runtime/environment identity mismatch")
    if manifest["audit"]["dataset_hashes"]!={p.name:sha(p) for p in FILES}:
        raise ValueError("Frozen dataset hash mismatch")
    if manifest["audit"]["review_sha256"]!=sha(REVIEW):
        raise ValueError("Review ledger hash mismatch")
    if manifest["audit"]["records"]!=400 or manifest["audit"]["exact_conflicts"]!=0:
        raise ValueError("Missing successful candidate audit")
    return FILES


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--regression-csv",type=Path,required=True)
    p.add_argument("--historical",action="append",type=Path,default=[])
    p.add_argument("--semantic-head",type=Path,default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/core-dev-v02-freeze.json")
    p.add_argument("--approve-reviewed-candidate",action="store_true",
                   help="Authorize documented AI-assisted annotation review and fixed protocol")
    a=p.parse_args()
    if a.output.exists():
        p.error("Manifest already exists; use a new path, do not overwrite a frozen record")
    audit=audit_candidate(a.regression_csv,a.historical)
    identity=runtime_identity(a.semantic_head,a.device)
    result={"schema":"core-dev-v02-freeze-1","status":"author_authorized" if a.approve_reviewed_candidate else "review_candidate",
            "created_utc":datetime.now(timezone.utc).isoformat(),
            "authorization":"AI-assisted review candidate approved by explicit local CLI flag" if a.approve_reviewed_candidate else None,
            "identity":identity,"audit":audit}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"status":result["status"],"records":audit["records"],
                      "changes":audit["changed_records"],"historical_rows":audit["historical_rows_checked"],
                      "shared_skeletons":len(audit["cross_partition_masked_skeletons"]),
                      "shared_surfaces":audit["cross_partition_surface_overlap"],"output":str(a.output)},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
