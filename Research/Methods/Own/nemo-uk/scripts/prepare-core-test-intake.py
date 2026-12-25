"""M06A: deterministic TEST reserve intake, no TN inference or gold generation.

Run by the dataset custodian in nemo-uk with an external reserve directory. Output only
IDs, provenance and hashes, never raw TEST text in stdout. Existing
reserve and development files are read-only.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

SOURCES=("ukwiki","ubertext_news","ubertext_social","ubertext_fiction","rada","parlamint")
PINNED_TEST_SHA="10a8a06eff9f4f8455c0451f777b8b5662dc55bc8160c222524ae0cadeb05a03"
SEED="tn-core-test-v1-natural-20261213"
QUOTA=100


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def rank(row):
    return hashlib.sha256((SEED+"\0"+row["id"]).encode()).hexdigest()


def select(rows,quota=QUOTA):
    """Fixed hash ordering; select whole raw excerpts, no class filters."""
    by_source=defaultdict(list)
    ids=set()
    group_source={}
    for r in rows:
        if r["id"] in ids or r["reserved_split"]!="test" or r["source"] not in SOURCES:
            raise ValueError("Invalid reserve record identity")
        ids.add(r["id"])
        for key in ("document_id","split_group_id","raw_text","raw_text_sha256"):
            if not isinstance(r.get(key),str) or not r[key]:
                raise ValueError("Missing reserve field "+key)
        if hashlib.sha256(r["raw_text"].encode("utf-8")).hexdigest()!=r["raw_text_sha256"]:
            raise ValueError("Raw text digest mismatch")
        if group_source.setdefault(r["split_group_id"],r["source"])!=r["source"]:
            raise ValueError("Group spans multiple sources; investigate before sampling")
        by_source[r["source"]].append(r)
    picked=[]
    for source in SOURCES:
        ordered=sorted(by_source[source],key=lambda r:(rank(r),r["id"]))
        seen_groups=set()
        seen_documents=set()
        chosen=[]
        for r in ordered:
            if r["split_group_id"] in seen_groups or r["document_id"] in seen_documents:
                continue
            chosen.append(r)
            seen_groups.add(r["split_group_id"])
            seen_documents.add(r["document_id"])
            if len(chosen)==quota:
                break
        if len(chosen)!=quota:
            raise ValueError("Insufficient distinct groups/documents: "+source)
        for i,r in enumerate(chosen,1):
            picked.append({"sample_id":f"natural-{source}-{i:03d}",
                **{k:r[k] for k in ("id","source","document_id","split_group_id",
                   "raw_text_sha256","source_snapshot","archive_sha256")},
                "selection_rank":rank(r)})
    return picked


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reserve-dir",type=Path,required=True,help="External balanced-raw-corpus-v2.0 directory")
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output",type=Path)
    mode.add_argument("--verify-existing",type=Path,help="Verify the already selected sample without writing a new manifest")
    a=p.parse_args()
    if a.output is not None and a.output.exists():
        p.error("Intake manifest exists; preserve original")
    manifest_path=a.reserve_dir/"manifest.json"
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    test_path=a.reserve_dir/"test-reserve.jsonl"
    if sha(test_path)!=PINNED_TEST_SHA or manifest["artifacts"][test_path.name]["sha256"]!=PINNED_TEST_SHA:
        raise ValueError("Reserve differs from pinned v2.0")
    rows=list(records(test_path))
    if Counter(r["source"] for r in rows)!={s:750 for s in SOURCES}:
        raise ValueError("Unexpected TEST reserve quotas")
    test_groups={r["split_group_id"] for r in rows}
    test_docs={r["document_id"] for r in rows}
    for name,count in (("development",250),("validation",500)):
        path=a.reserve_dir/(name+"-reserve.jsonl")
        if sha(path)!=manifest["artifacts"][path.name]["sha256"]:
            raise ValueError("Reserve checksum mismatch: "+name)
        prior=list(records(path))
        if Counter(r["source"] for r in prior)!={s:count for s in SOURCES}:
            raise ValueError("Unexpected earlier reserve quotas")
        if test_groups&{r["split_group_id"] for r in prior} or test_docs&{r["document_id"] for r in prior}:
            raise ValueError("Document/group contamination between reserves")
    chosen=select(rows)
    output={"schema":"tn-core-test-natural-intake-1","status":"UNANNOTATED_CUSTODIAN_SAMPLE",
        "source_manifest_sha256":sha(manifest_path),"test_reserve_sha256":PINNED_TEST_SHA,
        "seed":SEED,"source_quotas":{s:QUOTA for s in SOURCES},"sample_count":len(chosen),
        "samples":chosen,"limitations":["Not a gold dataset or leakage certificate.",
        "Fresh cross-repository exposure audit and independent annotation remain required.",
        "Natural excerpt selection is source-balanced, not a population frequency estimate."]}
    if a.verify_existing is not None:
        existing=json.loads(a.verify_existing.read_text(encoding="utf-8"))
        if existing!=output:
            raise ValueError("Existing intake manifest does not match pinned reserve and selection")
        print(json.dumps({"status":"EXISTING_INTAKE_VERIFIED","sample_count":len(chosen),
                          "source_quotas":output["source_quotas"]}))
        return
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(output,f,ensure_ascii=False,indent=2);f.write("\n")
    print(json.dumps({"status":output["status"],"sample_count":len(chosen),
                      "source_quotas":output["source_quotas"]}))


if __name__=="__main__":
    main()
