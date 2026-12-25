"""Replay recorded MLM scores; no model, NeMo, or WFST dependency.

DEV diagnostics only. Compare acceptance thresholds without rerunning
the scorer. Do not choose a deployment threshold from this fixture.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = ("pll", "mean_pll", "span_mean_pll")
THRESHOLDS = {
    "pll": (0, 1, 2, 3, 5, 8),
    "mean_pll": (0, .1, .2, .3, .5, 1),
    "span_mean_pll": (0, .1, .2, .3, .5, 1),
}


def ratio(n, d):
    return {"numerator": n, "denominator": d, "value": n/d if d else None}


def semantic_key(row):
    return row["class"], row.get("interpretation"), row["text"]


def rank(rows, mode):
    """Same semantic grouping and tie behavior as LM-01."""
    groups = {}
    for row in rows:
        key = semantic_key(row)
        score = row["scores"][mode]
        if not math.isfinite(score):
            raise ValueError("Nonfinite score")
        if key in groups and groups[key][0] != score:
            raise ValueError("Inconsistent duplicate score")
        groups.setdefault(key, (score, row["candidate_id"]))
    ranked = sorted(groups.values(), key=lambda x: (-x[0], x[1]))
    if len(ranked) < 2:
        return None, None
    margin = ranked[0][0] - ranked[1][0]
    return (ranked[0][1] if margin > 1e-6 else None), margin


def inspect_report(report, records, dataset_hash):
    if report["dataset_sha256"] != dataset_hash:
        raise ValueError("Report and development fixture hashes differ")
    if report["scope"] != "DEV_SMOKE_ONLY":
        raise ValueError("Expected DEV smoke report")
    if report["min_margin"] != 0:
        raise ValueError("Replay requires original unthresholded scores")
    gold = {r["id"]: r for r in records}
    if len(gold) != len(records):
        raise ValueError("Duplicate fixture IDs")
    baseline = {r["id"]: r for r in report["records"]["rule"]}
    if set(gold) != set(baseline) or len(baseline) != len(report["records"]["rule"]):
        raise ValueError("Rule results and fixture IDs differ")
    targets = {}
    for rid, record in gold.items():
        for target in record["targets"]:
            a, b = target["start"], target["end"]
            if not 0 <= a < b <= len(record["text"]) or record["text"][a:b] != target["surface"]:
                raise ValueError("Invalid target coordinates")
            key = (rid, a, b)
            if key in targets:
                raise ValueError("Duplicate target")
            accepted = {(x["class"], x.get("interpretation"), x["text"])
                        for x in target.get("accepted", [])}
            if bool(accepted) == bool(target.get("preserve", False)):
                raise ValueError("Specify accepted readings or preserve")
            targets[key] = {"accepted": accepted, "surface": target["surface"],
                            "preserve": target.get("preserve", False)}
    base = {}
    for rid, result in baseline.items():
        for row in result["targets"]:
            key = (rid, row["start"], row["end"])
            if key not in targets or key in base:
                raise ValueError("Unexpected or duplicate baseline target")
            selected = tuple(row["selected"]) if row["selected"] is not None else None
            base[key] = {"selected": selected, "preserved": row["preserved"]}
    if set(base) != set(targets):
        raise ValueError("Missing baseline target")
    trace = {}
    for row in report["trace"]:
        rid = row["record_id"]
        span = row["request"]["span"]
        key = (rid, span["start"], span["end"])
        # A report may include an unannotated request. Refuse rather than
        # silently dropping it: this fixture is target-complete.
        if key not in targets or key in trace or span["surface"] != targets[key]["surface"]:
            raise ValueError("Unexpected or duplicate fallback target")
        if base[key]["selected"] is not None:
            raise ValueError("Fallback target already selected by rules")
        rows = row.get("rows", [])
        if len({x["candidate_id"] for x in rows}) != len(rows):
            raise ValueError("Duplicate score candidate ID")
        options = {x["candidate_id"]: x for x in row["request"]["options"]}
        if rows and set(options) != {x["candidate_id"] for x in rows}:
            raise ValueError("Score and option candidate IDs differ")
        for x in rows:
            option = options[x["candidate_id"]]
            if semantic_key(x) != (option["semiotic_class"], option["interpretation"], option["text"]):
                raise ValueError("Score candidate differs from original option")
        if rows:
            for mode in MODES:
                predicted, margin = rank(rows, mode)
                actual, stored = row["decisions"][mode]
                if predicted != actual or ((margin is None) != (stored is None)) or (
                    margin is not None and not math.isclose(margin, stored, abs_tol=1e-8)):
                    raise ValueError("Recorded decision differs from replay")
        trace[key] = row
    if len(trace) != report["request_count"]:
        raise ValueError("Request count mismatch")
    return targets, base, trace


def evaluate(targets, base, trace, mode, threshold, *, defer_unresolved_mode=False):
    counts = Counter()
    failures = []
    for key, target in targets.items():
        accepted = target["accepted"]
        selected = base[key]["selected"]
        preserved = base[key]["preserved"]
        row = trace.get(key)
        if row is not None and row.get("rows"):
            counts["scored_requests"] += 1
            candidate_id, margin = rank(row["rows"], mode)
            if candidate_id is None:
                # Equal spoken output across different meanings is a
                # semantic ambiguity, but may be a correct spoken result.
                # Diagnostic only; do not change the selected class.
                highest = max(x["scores"][mode] for x in row["rows"])
                top = [x for x in row["rows"] if highest - x["scores"][mode] <= 1e-6]
                if len({semantic_key(x) for x in top}) > 1 and len({x["text"] for x in top}) == 1:
                    counts["same_text_semantic_ties"] += 1
                    if not target["preserve"] and top[0]["text"] in {x[2] for x in accepted}:
                        counts["acceptable_same_text_ties"] += 1
            blocked = defer_unresolved_mode and row["request"]["reason"] == "context_does_not_resolve_interpretation"
            if blocked:
                counts["deferred_by_policy"] += 1
            elif candidate_id is not None and margin > max(threshold, 1e-6):
                candidate = next(x for x in row["rows"] if x["candidate_id"] == candidate_id)
                selected = semantic_key(candidate)
                preserved = False
                counts["fallback_selected"] += 1
                if selected in accepted:
                    counts["fallback_correct"] += 1
                elif target["preserve"]:
                    counts["fallback_preserve_violation"] += 1
                else:
                    counts["fallback_wrong"] += 1
        if target["preserve"]:
            counts["preserve_total"] += 1
            counts["preserve_correct"] += bool(preserved and selected is None)
        else:
            counts["normal_total"] += 1
            counts["selected"] += selected is not None
            counts["correct"] += selected in accepted
            counts["spoken_correct"] += selected is not None and selected[2] in {x[2] for x in accepted}
        ok = (preserved and selected is None) if target["preserve"] else selected in accepted
        if not ok:
            failures.append({"id": key[0], "start": key[1], "end": key[2],
                             "surface": target["surface"], "selected": selected,
                             "accepted": sorted(accepted, key=str), "preserve": target["preserve"]})
    return {
        "threshold": threshold, "defer_unresolved_mode": defer_unresolved_mode,
        "counts": dict(counts),
        "selection_coverage": ratio(counts["selected"], counts["normal_total"]),
        "selective_accuracy": ratio(counts["correct"], counts["selected"]),
        "span_success": ratio(counts["correct"], counts["normal_total"]),
        "spoken_success": ratio(counts["spoken_correct"], counts["normal_total"]),
        "preservation": ratio(counts["preserve_correct"], counts["preserve_total"]),
        "fallback_accuracy": ratio(counts["fallback_correct"], counts["fallback_selected"]),
        "failures": failures,
    }


def analyze(report, records, digest):
    targets, base, trace = inspect_report(report, records, digest)
    results = {}
    for mode in MODES:
        replay = evaluate(targets, base, trace, mode, 0)
        expected = report["metrics"][mode]
        for current, old in (("selection_coverage", "selection_coverage"),
                             ("selective_accuracy", "selective_accuracy"),
                             ("span_success", "end_to_end_span_success"),
                             ("preservation", "preserve_success")):
            if replay[current] != expected[old]:
                raise ValueError("Replay differs from original metric: " + old)
        results[mode] = {
            "raw": replay,
            "threshold_sweep": [evaluate(targets, base, trace, mode, t) for t in THRESHOLDS[mode]],
            "defer_unresolved_mode_sweep": [evaluate(targets, base, trace, mode, t, defer_unresolved_mode=True)
                                            for t in THRESHOLDS[mode]],
        }
    return {"model": report["model"], "model_revision": report["model_revision"],
            "source_revision": report["revision"], "device": report["device"],
            "dataset_sha256": digest, "request_count": len(trace), "modes": results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reports", nargs="+", type=Path)
    p.add_argument("--input", type=Path, default=ROOT / "data/lm-dev.jsonl")
    p.add_argument("--output", type=Path, default=ROOT / "outputs/lm05-diagnostics.json")
    a = p.parse_args()
    data = a.input.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    records = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in a.reports]
    for key in ("revision", "grammar_fingerprint", "dataset_sha256", "min_margin",
                "batch_size", "max_tokens", "device"):
        if len({r[key] for r in reports}) != 1:
            p.error("Incompatible report configurations: " + key)
    result = {"scope": "DEV_OFFLINE_DIAGNOSTICS_NOT_CALIBRATION",
              "dataset_sha256": digest, "models": [analyze(r, records, digest) for r in reports]}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for model in result["models"]:
        print(model["model"])
        for mode, info in model["modes"].items():
            v = info["raw"]
            print(mode, "correct", v["span_success"], "preserve", v["preservation"])
    print(a.output)


if __name__ == "__main__":
    main()
