"""Shared score tolerance, record comparison and decision fingerprints."""
from dataclasses import asdict
import hashlib
import json
import math

ABS_TOL = 1e-3
FLOAT_FIELDS = ("pll", "mean_pll", "span_mean_pll")
TOKEN_FIELDS = ("tokens", "span_tokens")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def decision_digest(result):
    # Numerical PLL differences are checked separately. Preserve candidate rank,
    # decisions, semantic sources, abstention reasons and realization records.
    traces = []
    for trace in result.trace:
        t = dict(trace)
        t.pop("pll_margin", None)
        if "scores" in t:
            t["scores"] = [x["text"] for x in t["scores"]]
        traces.append(t)
    return digest({"decisions": [asdict(d) for d in result.decisions],
                   "trace": traces, "protected": [asdict(p) for p in result.protected_spans],
                   "temporal": result.temporal_realizations, "quantity": result.quantity_realizations,
                   "compound": result.compound_compositions, "numeric": result.numeric_resolutions,
                   "lexical": result.lexical_resolutions})


def compare_records(base, candidate):
    if [r["id"] for r in base] != [r["id"] for r in candidate]:
        raise ValueError("Record identity mismatch")
    diff = {"output_mismatches": 0, "decision_or_rank_mismatches": 0,
            "scorer_inventory_mismatches": 0, "score_pairs": 0, "score_failures": 0,
            "provider_errors": 0, "max_abs_error": {k: 0. for k in FLOAT_FIELDS}}
    for a, b in zip(base, candidate, strict=True):
        diff["output_mismatches"] += a["output_sha256"] != b["output_sha256"]
        diff["decision_or_rank_mismatches"] += a["decision_sha256"] != b["decision_sha256"]
        aa, bb = a["scores"], b["scores"]
        if [s["key"] for s in aa] != [s["key"] for s in bb]:
            diff["scorer_inventory_mismatches"] += 1
            continue
        for x, y in zip(aa, bb, strict=True):
            if "error" in x or "error" in y:
                diff["provider_errors"] += 1
                continue
            diff["score_pairs"] += 1
            failed = any(x[k] != y[k] for k in TOKEN_FIELDS)
            for k in FLOAT_FIELDS:
                error = abs(x[k]-y[k])
                if not math.isfinite(error):
                    failed = True
                    continue
                diff["max_abs_error"][k] = max(diff["max_abs_error"][k], error)
                failed |= error > ABS_TOL
            diff["score_failures"] += failed
    diff["passed"] = diff["score_pairs"] > 0 and not any(diff[k] for k in (
        "output_mismatches", "decision_or_rank_mismatches", "scorer_inventory_mismatches",
        "score_failures", "provider_errors"))
    return diff
