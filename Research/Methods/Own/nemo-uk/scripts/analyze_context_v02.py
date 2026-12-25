"""Compare TF-IDF and frozen encoder reports by evidence and context family."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import defaultdict

from generate_context_dev import ROOT, validate
from context_classifier import summarize
from context_encoder import group_metrics, read_baseline


def evidence_metrics(predictions, records):
    groups = defaultdict(list)
    for p in predictions:
        groups[records[p["id"]]["evidence"]].append(p)
    return {key: {"metrics": summarize(rows), "groups": group_metrics(rows, records)}
            for key, rows in sorted(groups.items())}


def compare(rows, baseline, encoder, digest, baseline_digest):
    masks, _ = read_baseline(baseline, rows, digest)
    if (encoder["scope"] != "FROZEN_ENCODER_SYNTHETIC_DEV_ONLY" or
            encoder["dataset_sha256"] != digest or encoder["baseline_sha256"] != baseline_digest):
        raise ValueError("Incompatible encoder report")
    result = {}
    for split in ("calibration","validation"):
        records = {r["id"]:r for r in rows if r["split"]==split}
        methods = {f"tfidf_{mode}": item["splits"][split]["wfst_rows"]
                   for mode,item in baseline["modes"].items()}
        methods.update({f"encoder_{mode}": item["splits"][split]["rows"]
                        for mode,item in encoder["modes"].items()})
        result[split] = {}
        for method,predictions in methods.items():
            if len(predictions)!=len(records) or {p["id"] for p in predictions}!=set(records):
                raise ValueError("Incomplete predictions")
            for p in predictions:
                r=records[p["id"]]
                if (p["gold"]!=r["decision"] or p["family"]!=r["family"] or
                        tuple(sorted(p["permitted"]))!=masks[p["id"]] or
                        p["prediction"] not in masks[p["id"]]):
                    raise ValueError("Inconsistent prediction or mask")
            result[split][method] = {
                "overall": summarize(predictions),
                "groups": group_metrics(predictions, records),
                "by_evidence": evidence_metrics(predictions, records),
                "errors": [{"id":p["id"],"text":records[p["id"]]["text"],
                            "evidence":records[p["id"]]["evidence"],
                            "gold":p["gold"],"predicted":p["prediction"]}
                           for p in predictions if p["gold"]!=p["prediction"]]}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,default=ROOT/"outputs/context-dev-v0.2.jsonl")
    p.add_argument("--baseline",type=Path,default=ROOT/"outputs/context-classifier-v02.json")
    p.add_argument("--encoder",type=Path,default=ROOT/"outputs/context-encoder-v02.json")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/context-v02-analysis.json")
    a=p.parse_args()
    rows=validate([json.loads(line) for line in a.input.read_text(encoding="utf-8").splitlines() if line.strip()])
    canonical="".join(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n" for r in rows).encode()
    baseline_raw=a.baseline.read_bytes()
    digest=hashlib.sha256(canonical).hexdigest()
    report={"scope":"PROVISIONAL_SYNTHETIC_DEV_V02","dataset_sha256":digest,
            "splits":compare(rows,json.loads(baseline_raw),json.loads(a.encoder.read_bytes()),
                             digest,hashlib.sha256(baseline_raw).hexdigest())}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for name,m in report["splits"]["validation"].items():
        print(name,m["overall"]["decision_accuracy"],m["overall"]["preservation"])
    print(a.output)


if __name__=="__main__":
    main()
