"""Post-hoc DEV evidence policy; not an automatic runtime selector.

Use only original text, surface shape and available labels. No gold
labels or evidence annotations enter the policy. Scope: one colon span,
positive explicit ordered unit pairs, conservative ambiguity handling.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from generate_context_dev import ROOT, validate
from context_classifier import summarize
from context_encoder import group_metrics, read_baseline

HOUR = r"годин(?:а|и|у|і|ою|ах|ами)?"
MINUTE = r"хвилин(?:а|и|у|і|ою|ах|ами)?"
SECOND = r"секунд(?:а|и|у|і|ою|ах|ами)?"
PAIR_GAP = r"(?:\s+(?:і|й|та|потім)\s+|\s*,\s*(?:потім\s+)?)"
DECLARATION = re.compile(r"\b(?:формат\w*|запис\w*|подано|наведен\w*|означа\w*|"
                         r"зафіксован\w*|вимірян\w*|чита\w*|перед двокрапкою|"
                         r"перше число|використано)\b", re.I)
DURATION_CUE = re.compile(r"\b(?:тривал\w*|трива(?:в|є|ють|ти|тиме|тимуть|ємо|єш|єте)|хронометраж\w*|таймер\w*|"
                          r"час\s+(?:відтворення|монтажу|очікування|роботи|в дорозі))\b", re.I)
MISSING = re.compile(r"\b(?:без\s+(?:одиниць|пояснення)|одиниц\w*\s+не\s+вказано)\b", re.I)
NEGATION = re.compile(r"\b(?:не|або|чи)\b", re.I)


def unit_pair(text, first, second):
    # Ordered direct pair or explicit two-field positional definition.
    direct = rf"\b{first}\b{PAIR_GAP}\b{second}\b"
    ordered = (rf"\b{first}\b\s+перед\s+двокрапкою\s*,?\s*(?:а\s+)?\b{second}\b"
               rf"\s+після(?:\s+неї)?")
    fields = (rf"\bперше число\s+(?:означає|є)\s+\b{first}\b\s*,\s*"
              rf"друге\s*(?:—|–|-)?\s*(?:означає|є)?\s*\b{second}\b")
    return any(re.search(p, text, re.I) for p in (direct, ordered, fields))


def evidence_decision(record, permitted, *, defer_duration=False):
    """Return (forced label or None, reason). None delegates to encoder.

    Restrict to single numeric expression and a single sentence clause
    around the span. Do not infer unit order from domain/topic alone.
    """
    if record["shape"] != "colon" or not re.fullmatch(r"[0-9]+:[0-9]{2}", record["surface"]):
        return None, "out_of_scope"
    a, b = record["start"], record["end"]
    text = record["text"]
    if text[a:b] != record["surface"]:
        raise ValueError("Source/span mismatch")
    left = re.split(r"[.!?;\n]", text[:a])[-1]
    right = re.split(r"[.!?;\n]", text[b:])[0]
    context = left + " " + right
    if re.search(r"[0-9]", context):
        return None, "multiple_expressions"
    if MISSING.search(context):
        return "KEEP", "explicit_missing_units"
    if DECLARATION.search(context) and not NEGATION.search(context):
        matches = []
        for mode, first, second in (("HM", HOUR, MINUTE), ("MS", MINUTE, SECOND)):
            if unit_pair(context, first, second):
                matches.append("DURATION/" + mode)
        if len(matches) > 1:
            return "KEEP", "conflicting_unit_pairs"
        if matches:
            if matches[0] not in permitted:
                return "KEEP", "explicit_mode_unavailable"
            return matches[0], "explicit_ordered_units"
    if defer_duration and DURATION_CUE.search(context):
        return "KEEP", "duration_without_verified_mode"
    return None, "no_verified_unit_pair"


def replay_policy(records, predictions, *, defer_duration=False):
    rows = []
    for p in predictions:
        record = records[p["id"]]
        forced, reason = evidence_decision(record, p["permitted"], defer_duration=defer_duration)
        rows.append({**p, "prediction": p["prediction"] if forced is None else forced,
                     "original_prediction": p["prediction"], "policy_reason": reason})
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT/"outputs/context-dev-v0.2.jsonl")
    p.add_argument("--baseline", type=Path, default=ROOT/"outputs/context-classifier-v02.json")
    p.add_argument("--encoder", type=Path, default=ROOT/"outputs/context-encoder-v02.json")
    p.add_argument("--output", type=Path, default=ROOT/"outputs/context-evidence-v02.json")
    a = p.parse_args()
    records = validate([json.loads(l) for l in a.input.read_text(encoding="utf-8").splitlines() if l.strip()])
    digest = hashlib.sha256("".join(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n" for r in records).encode()).hexdigest()
    base_raw = a.baseline.read_bytes()
    masks,_ = read_baseline(json.loads(base_raw), records, digest)
    encoder = json.loads(a.encoder.read_bytes())
    if (encoder["scope"]!="FROZEN_ENCODER_SYNTHETIC_DEV_ONLY" or encoder["dataset_sha256"]!=digest
            or encoder["baseline_sha256"]!=hashlib.sha256(base_raw).hexdigest()):
        raise ValueError("Incompatible encoder report")
    report = {"scope":"POST_HOC_DEV_POLICY_DIAGNOSTIC","dataset_sha256":digest,"modes":{}}
    for mode, data in encoder["modes"].items():
        result = {}
        for split in ("calibration","validation"):
            lookup = {r["id"]:r for r in records if r["split"]==split}
            predictions = data["splits"][split]["rows"]
            if len(predictions)!=len(lookup) or {p["id"] for p in predictions}!=set(lookup):
                raise ValueError("Incomplete predictions")
            for row in predictions:
                if (row["gold"]!=lookup[row["id"]]["decision"] or tuple(sorted(row["permitted"]))!=masks[row["id"]]
                        or row["family"]!=lookup[row["id"]]["family"] or row["prediction"] not in row["permitted"]):
                    raise ValueError("Invalid prediction")
            policies = {"encoder_only":predictions,
                        "explicit_evidence":replay_policy(lookup,predictions),
                        "explicit_and_conservative":replay_policy(lookup,predictions,defer_duration=True)}
            result[split] = {k:{"metrics":summarize(v),"groups":group_metrics(v,lookup),"rows":v}
                             for k,v in policies.items()}
        report["modes"][mode] = result
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for mode,data in report["modes"].items():
        print(mode, {k:v["metrics"]["decision_accuracy"] for k,v in data["validation"].items()})
    print(a.output)


if __name__ == "__main__":
    main()
