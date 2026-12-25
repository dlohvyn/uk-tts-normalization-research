"""LM-12: CARDINAL feature provenance and oracle filtering of saved MLM scores.

No neural model calls, no new graph relation, no runtime selector change.
Scope: bare positive ASCII integers with at most 12 digits. Reconstruct
provenance from existing deterministic feature-specific WFST branches.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter

from generate_context_dev import ROOT
from rank_cardinal_morph import validate_records, winner, summarize as summarize_lm11
from mlm_resolver import MODES

POLICIES = ("unfiltered", "oracle_case", "oracle_features")


def surface_provenance(surfaces):
    """Each output maps to ALL feature bundles that license that output.

    Reuse original cardinal_graph; iterate features outside the surface
    loop so each graph is built only once and released after use.
    """
    from pynini.lib import rewrite
    import pynini
    from nemo_text_processing.text_normalization.uk.candidates import feature_combinations
    from nemo_text_processing.text_normalization.uk.taggers.cardinal import cardinal_graph

    values = sorted(set(surfaces))
    if any(not re.fullmatch(r"[1-9][0-9]{0,11}", s) for s in values):
        raise ValueError("Only bare positive CARDINAL surfaces supported")
    result = {s: defaultdict(list) for s in values}
    for case, gender, animacy in feature_combinations():
        graph = cardinal_graph(case, gender, animacy)
        for raw in values:
            try:
                text = rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)), graph)
            except rewrite.Error as exc:
                # A valid in-domain value should work in all bundles.
                raise ValueError(f"Missing deterministic form: {raw}/{case}/{gender}/{animacy}") from exc
            result[raw][text].append({"case":case,"gender":gender,
                "animacy":animacy if case=="acc" else None})
        del graph
    return {s:dict(items) for s,items in result.items()}


def compatible(bundle, features, policy):
    if policy not in POLICIES:
        raise ValueError("Unknown filter policy")
    if policy == "unfiltered":
        return True
    case = features["case"]
    if bundle["case"] != case:
        return False
    if policy == "oracle_case":
        return True
    if features.get("gender") is not None and bundle["gender"] != features["gender"]:
        return False
    # The relation distinguishes animacy only in accusative.
    if case=="acc" and features.get("animacy") is not None:
        return bundle["animacy"] == features["animacy"]
    return True


def validate_archive(report, records, digest, grammar_fingerprint):
    if (report["scope"]!="ORACLE_CARDINAL_PROVISIONAL_DEV" or
        report["dataset_sha256"]!=digest or report["grammar_fingerprint"]!=grammar_fingerprint):
        raise ValueError("Incompatible LM-11 archive or grammar fingerprint")
    lookup = {r["id"]:r for r in records}
    archived = report["records"]
    if len(archived)!=len(lookup) or {r["id"] for r in archived}!=set(lookup):
        raise ValueError("Incomplete or duplicate archived records")
    for row in archived:
        r = lookup[row["id"]]
        if (row["source"]!=r["text"] or row["surface"]!=r["surface"] or
            row["case"]!=r["features"]["case"] or row["accepted"]!=r["accepted"]):
            raise ValueError("Archived record differs from fixture")
        candidates = row["candidates"]
        if (row["candidate_limit_reached"] or row["scoring_error"] is not None or
            row["candidate_count"]!=len(candidates) or
            len({c["text"] for c in candidates})!=len(candidates) or
            not candidates or any(c["scores"] is None for c in candidates)):
            raise ValueError("Complete untruncated candidate scores required")
        for c in candidates:
            expected = r["text"][:r["start"]]+c["text"]+r["text"][r["end"]:]
            if c["sentence"]!=expected:
                raise ValueError("Candidate context mismatch")
        if row["candidate_recall"]!=bool(set(r["accepted"]) & {c["text"] for c in candidates}):
            raise ValueError("Candidate recall mismatch")
        for mode in ("wfst",*MODES):
            if winner(candidates,mode)!=row["selected"][mode]:
                raise ValueError("Archived winner differs from replay")
    if summarize_lm11(archived)!=report["overall"]:
        raise ValueError("Archived metrics differ from replay")
    return lookup


def filter_record(record, archived, provenance, policy):
    candidates = archived["candidates"]
    # Do not infer provenance for a missing branch or silently add
    # new candidates. Require exact parity with the scored relation.
    if {c["text"] for c in candidates} != set(provenance):
        raise ValueError(f"Feature/weighted relation mismatch: {record['id']}")
    retained = [c for c in candidates if any(compatible(b,record["features"],policy)
                                            for b in provenance[c["text"]])]
    selected = {m:winner(retained,m) for m in ("wfst",*MODES)}
    selected["unique"] = retained[0]["text"] if len(retained)==1 else None
    return {"id":record["id"],"case":record["features"]["case"],
            "features":record["features"],"accepted":record["accepted"],
            "retained":[c["text"] for c in retained],
            "candidate_count":len(candidates),"retained_count":len(retained),
            "candidate_recall":bool(set(record["accepted"]) & {c["text"] for c in retained}),
            "selected":selected,
            "original_masked_rows":sum(c["scores"]["tokens"] for c in candidates),
            "potential_masked_rows":sum(c["scores"]["tokens"] for c in retained)
                if len(retained)>1 else 0}


def summarize(rows):
    def ratio(n,d):
        return {"numerator":n,"denominator":d,"value":n/d if d else None}
    out = {"candidate_recall":ratio(sum(r["candidate_recall"] for r in rows),len(rows)),
           "original_candidates":sum(r["candidate_count"] for r in rows),
           "retained_candidates":sum(r["retained_count"] for r in rows),
           "unique_retained":sum(r["retained_count"]==1 for r in rows),
           "empty_retained":sum(r["retained_count"]==0 for r in rows),
           "original_masked_rows":sum(r["original_masked_rows"] for r in rows),
           "potential_masked_rows":sum(r["potential_masked_rows"] for r in rows),
           "modes":{}}
    for mode in ("unique","wfst",*MODES):
        selected = [r for r in rows if r["selected"][mode] is not None]
        correct = sum(r["selected"][mode] in r["accepted"] for r in selected)
        out["modes"][mode] = {"coverage":ratio(len(selected),len(rows)),
                               "selective_accuracy":ratio(correct,len(selected)),
                               "span_success":ratio(correct,len(rows))}
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,default=ROOT/"data/cardinal-morph-dev.jsonl")
    p.add_argument("--scores",type=Path,default=ROOT/"outputs/cardinal-morph-ranking.json")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/cardinal-feature-audit.json")
    a=p.parse_args()
    from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
    from run_tests import revision
    raw=a.input.read_bytes()
    records=validate_records([json.loads(l) for l in raw.decode().splitlines() if l.strip()])
    source=a.scores.read_bytes()
    archived=json.loads(source)
    digest=hashlib.sha256(raw).hexdigest()
    grammar=fingerprint()
    lookup=validate_archive(archived,records,digest,grammar)
    start=perf_counter()
    provenance=surface_provenance(r["surface"] for r in records)
    provenance_seconds=perf_counter()-start
    result={"scope":"ORACLE_FEATURE_PROVISIONAL_DEV_NOT_RUNTIME_ACCURACY",
            "revision":revision(ROOT),"source_revision":archived["revision"],
            "dataset_sha256":digest,"scores_sha256":hashlib.sha256(source).hexdigest(),
            "grammar_fingerprint":grammar,"model":archived["model"],
            "model_revision":archived["model_revision"],
            "provenance_seconds":provenance_seconds,
            "surface_provenance":provenance,"policies":{}}
    for policy in POLICIES:
        rows=[filter_record(lookup[r["id"]],r,provenance[r["surface"]],policy)
              for r in archived["records"]]
        groups=defaultdict(list)
        for row in rows:
            groups[row["case"]].append(row)
        result["policies"][policy]={"overall":summarize(rows),
            "by_case":{k:summarize(v) for k,v in sorted(groups.items())},"records":rows}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for policy,value in result["policies"].items():
        print(policy,json.dumps(value["overall"],ensure_ascii=False))
    print(a.output)


if __name__=="__main__":
    main()
