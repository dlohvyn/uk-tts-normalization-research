"""Structural detector audit on provisional DEV; never pass gold as locks."""
import argparse
from collections import Counter
import json
from pathlib import Path
from dataclasses import asdict
from uk_tn_runtime.protection import detect_structural, validate_locks, intersects
from validate_protection_dev import read, ROOT

OPAQUE={"opaque_identifier","opaque_electronic"}


def ratio(n,d):
    return {"numerator":n,"denominator":d,"value":n/d if d else None}


def audit(rows):
    counts=Counter()
    records=[]
    for r in rows:
        automatic=detect_structural(r["text"])
        explicit=validate_locks(r["text"],r.get("protection_input",[]))
        # Only mixed/complex opaque targets belong to this detector.
        # Numeric-only copy requests require contextual policy, not shape.
        opaque=[t for t in r["targets"] if t.get("protection_reason") in OPAQUE
                and not (t["surface"].isascii() and t["surface"].isdigit())]
        gold={(t["start"],t["end"]) for t in opaque}
        detected={(s.start,s.end) for s in automatic}
        normals=[t for t in r["targets"] if t["action"]=="NORMALIZE"]
        false_protected=[t for t in normals if intersects(t["start"],t["end"],automatic)]
        counts["gold_opaque"]+=len(gold)
        counts["automatic_detected"]+=len(detected)
        counts["exact_matches"]+=len(gold&detected)
        counts["normalizable_targets"]+=len(normals)
        counts["false_protected"]+=len(false_protected)
        counts["explicit_locks_validated"]+=len(explicit)
        counts["numeric_copy_requests_out_of_scope"]+=sum(
            t.get("protection_reason")=="opaque_identifier" and t["surface"].isascii()
            and t["surface"].isdigit() for t in r["targets"])
        records.append({"id":r["id"],"automatic":[asdict(s) for s in automatic],
                        "explicit":[asdict(s) for s in explicit],
                        "missed_opaque_spans":sorted(gold-detected),
                        "unmatched_detection_spans":sorted(detected-gold),
                        "false_protected_normalizable_spans":[[t["start"],t["end"]] for t in false_protected]})
    return {"records":records,"counts":dict(counts),
            "exact_boundary_precision":ratio(counts["exact_matches"],counts["automatic_detected"]),
            "exact_boundary_recall":ratio(counts["exact_matches"],counts["gold_opaque"]),
            "normalizable_overlap_rate":ratio(counts["false_protected"],counts["normalizable_targets"])}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=ROOT/"outputs/structural-protection-audit.json")
    a=p.parse_args()
    data={name:read(ROOT/"data"/name) for name in
          ("protection-context-dev-v01.jsonl","core-context-dev-v01.jsonl")}
    report={"scope":"PROVISIONAL_STRUCTURAL_DETECTOR_DIAGNOSTIC",
            "subsets":{name:audit(rows) for name,rows in data.items()},
            "limitations":"Provisional gold. Detection only, not runtime copy success. Numeric contextual copy, invalid values, and DEFER are outside this detector's scope."}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({name:{k:v for k,v in result.items() if k!="records"}
          for name,result in report["subsets"].items()},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
