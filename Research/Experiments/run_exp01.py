"""EXP-01: Standalone evaluation of the compositional candidate span detector.

Evaluates UK-Custom-Cascade-TN's compositional SpanDetector (create_default_detector)
on Core TEST text-only (1,100 records, 894 gold spans) and Extension TEST
(735 records, 837 gold spans), comparing:
  - all_candidates (root + nested unique intervals: reachability before selection)
  - root_only (maximal candidate intervals with no strictly enclosing candidate)
  - post-selection engine baselines (UK-Rule-Based-TN and LilNormalizer-UK v10)
    clearly distinguished as post-selection outputs rather than pre-selection graphs.
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "Research/Experiments"))
sys.path.insert(0, str(REPO_ROOT / "Research/Methods/Own/uk-custom-cascade-tn/src"))

from metrics import latency_summary, load_jsonl, prf1, safe_ratio  # noqa: E402
from uk_custom_cascade_tn.normalization.span_detection.contracts import DetectionConfig, DetectionInput  # noqa: E402
from uk_custom_cascade_tn.normalization.span_detection.detector import create_default_detector  # noqa: E402


def _maximal_intervals(intervals: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """Keep candidate intervals not strictly contained inside another candidate interval."""
    ordered = sorted(intervals, key=lambda p: (p[0], -p[1]))
    kept: set[tuple[int, int]] = set()
    for a, b in ordered:
        if any(oa <= a and b <= ob and (oa, ob) != (a, b) for oa, ob in kept):
            continue
        kept.add((a, b))
    return kept


def _eval_split(name: str, records: list[dict], detector, baseline_preds: dict[str, dict[str, list[dict]]]) -> dict:
    cfg = DetectionConfig()
    all_tp = all_fp = all_fn = 0
    root_tp = root_fp = root_fn = 0
    total_unique_cands = 0
    total_root_cands = 0
    total_derivs = 0
    total_gold = 0
    neg_records = 0
    neg_with_cand = 0
    pos_records = 0
    deriv_status = Counter()
    latencies_ms: list[float] = []
    class_all_hit = Counter()
    class_root_hit = Counter()
    class_tot = Counter()
    multi_deriv_intervals = 0
    nested_extra_nodes = 0
    by_cohort: dict[str, Counter] = defaultdict(Counter)

    for rec in records:
        text = rec["text"]
        gold = rec["spans"]
        cohort = rec["cohort"]
        gold_bounds = {(s["start"], s["end"]) for s in gold}
        total_gold += len(gold_bounds)
        if not gold_bounds:
            neg_records += 1
        else:
            pos_records += 1

        inp = DetectionInput(text=text, language="uk")
        t0 = time.perf_counter()
        res = detector.detect(inp, cfg)
        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(lat_ms)
        deriv_status[res.status.value] += 1

        cands = res.get_candidates()
        all_intervals = {(c.start, c.end) for c in cands}
        root_intervals = _maximal_intervals(all_intervals)
        nested_extra_nodes += len(all_intervals - root_intervals)
        total_unique_cands += len(all_intervals)
        total_root_cands += len(root_intervals)
        for c in cands:
            n_d = len(c.hypotheses)
            total_derivs += n_d
            if n_d > 1:
                multi_deriv_intervals += 1
        if not gold_bounds and all_intervals:
            neg_with_cand += 1

        all_tp += len(all_intervals & gold_bounds)
        all_fp += len(all_intervals - gold_bounds)
        all_fn += len(gold_bounds - all_intervals)

        root_tp += len(root_intervals & gold_bounds)
        root_fp += len(root_intervals - gold_bounds)
        root_fn += len(gold_bounds - root_intervals)

        by_cohort[cohort]["gold"] += len(gold_bounds)
        by_cohort[cohort]["all_tp"] += len(all_intervals & gold_bounds)
        by_cohort[cohort]["root_tp"] += len(root_intervals & gold_bounds)
        by_cohort[cohort]["all_cands"] += len(all_intervals)
        by_cohort[cohort]["records"] += 1

        for s in gold:
            c = s["class"]
            key = (s["start"], s["end"])
            class_tot[c] += 1
            if key in all_intervals:
                class_all_hit[c] += 1
            if key in root_intervals:
                class_root_hit[c] += 1

    # Compare against post-selection engine boundaries from saved EXP-02 runs.
    baselines_out = {}
    for bname, preds in baseline_preds.items():
        btp = bfp = bfn = 0
        b_cands = 0
        for rec in records:
            p = preds.get(rec["id"], {})
            gold_bounds = {(s["start"], s["end"]) for s in rec["spans"]}
            active = [
                (sp["start"], sp["end"])
                for sp in (p.get("spans") or [])
                if sp.get("status") not in ("unresolved", "protected")
            ]
            p_set = set(active)
            b_cands += len(p_set)
            btp += len(p_set & gold_bounds)
            bfp += len(p_set - gold_bounds)
            bfn += len(gold_bounds - p_set)
        baselines_out[bname] = {
            "boundary": prf1(btp, bfp, bfn),
            "avg_spans_per_record": safe_ratio(b_cands, len(records)),
            "spans_to_gold_ratio": safe_ratio(b_cands, total_gold),
        }

    return {
        "split": name,
        "records": len(records),
        "positive_records": pos_records,
        "negative_records": neg_records,
        "gold_spans": total_gold,
        "statuses": dict(deriv_status),
        "all_candidates": {
            "boundary": prf1(all_tp, all_fp, all_fn),
            "total_unique_intervals": total_unique_cands,
            "avg_per_record": safe_ratio(total_unique_cands, len(records)),
            "cand_to_gold_ratio": safe_ratio(total_unique_cands, total_gold),
            "total_derivations": total_derivs,
            "avg_derivations_per_interval": safe_ratio(total_derivs, total_unique_cands),
            "multi_derivation_intervals": multi_deriv_intervals,
            "nested_extra_intervals": nested_extra_nodes,
            "neg_records_with_candidate": neg_with_cand,
            "neg_fp_record_rate": safe_ratio(neg_with_cand, neg_records),
        },
        "root_only_maximal": {
            "boundary": prf1(root_tp, root_fp, root_fn),
            "total_unique_intervals": total_root_cands,
            "avg_per_record": safe_ratio(total_root_cands, len(records)),
            "cand_to_gold_ratio": safe_ratio(total_root_cands, total_gold),
        },
        "latency": latency_summary(latencies_ms),
        "per_class": {
            c: {
                "gold": class_tot[c],
                "all_recall": safe_ratio(class_all_hit[c], class_tot[c]),
                "all_hits": class_all_hit[c],
                "root_recall": safe_ratio(class_root_hit[c], class_tot[c]),
                "root_hits": class_root_hit[c],
            }
            for c in sorted(class_tot)
        },
        "by_cohort": {
            ch: {
                "records": st["records"],
                "gold": st["gold"],
                "all_recall": safe_ratio(st["all_tp"], st["gold"]),
                "root_recall": safe_ratio(st["root_tp"], st["gold"]),
                "avg_cands": safe_ratio(st["all_cands"], st["records"]),
            }
            for ch, st in sorted(by_cohort.items())
        },
        "post_selection_baselines": baselines_out,
    }


def main() -> None:
    ds_root = REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset"
    full_core = {}
    for fn in ("natural.jsonl", "targeted.jsonl", "supplement.jsonl", "controls.jsonl"):
        for r in load_jsonl(ds_root / f"standard-core/test/records/{fn}"):
            full_core[r["id"]] = r
    core_refs = load_jsonl(ds_root / "standard-core/test/text-only/references.jsonl")
    core_inps = {r["id"]: r for r in load_jsonl(ds_root / "standard-core/test/text-only/inputs.jsonl")}
    core_recs = [
        {
            "id": r["id"],
            "text": core_inps[r["id"]]["text"],
            "spans": full_core[r["original_id"]].get("spans") or [],
            "cohort": r["cohort"],
        }
        for r in core_refs
    ]

    ext_raw = load_jsonl(ds_root / "standard-extension/test/records.jsonl")
    ext_recs = [
        {
            "id": r["id"],
            "text": r["text"],
            "spans": r.get("spans") or [],
            "cohort": "natural" if "natural" in (r.get("source") or {}).get("kind", "") else ("negative" if not r.get("spans") else "targeted"),
        }
        for r in ext_raw
    ]

    core_baselines = {
        "rule_based": {
            p["id"]: p
            for p in load_jsonl(REPO_ROOT / "Research/Experiments/runs/exp02_core_text_only_full_20261223_233911/rule_based/predictions.jsonl")
        },
        "lilnormalizer_uk_v10": {
            p["id"]: p
            for p in load_jsonl(REPO_ROOT / "Research/Experiments/runs/exp02_core_text_only_full_20261223_233911/lilnormalizer_uk_v10/predictions.jsonl")
        },
    }
    ext_baselines = {
        "rule_based": {
            p["id"]: p
            for p in load_jsonl(REPO_ROOT / "Research/Experiments/runs/exp02_extension_test_merged/rule_based/predictions.jsonl")
        },
        "lilnormalizer_uk_v10": {
            p["id"]: p
            for p in load_jsonl(REPO_ROOT / "Research/Experiments/runs/exp02_extension_test_merged/lilnormalizer_uk_v10/predictions.jsonl")
        },
    }

    detector = create_default_detector()
    out_dir = REPO_ROOT / "Research/Experiments/runs/exp01_compositional_detector"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "core_text_only": _eval_split("core_text_only", core_recs, detector, core_baselines),
        "extension_test": _eval_split("extension_test", ext_recs, detector, ext_baselines),
    }
    (out_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    for k, s in report.items():
        ac = s["all_candidates"]["boundary"]
        rc = s["root_only_maximal"]["boundary"]
        print(f"=== {k} (N={s['records']}, gold={s['gold_spans']}, statuses={s['statuses']}) ===")
        print(f"  ALL candidates : P={ac['precision']:.4f} R={ac['recall']:.4f} F1={ac['f1']:.4f} cands={s['all_candidates']['total_unique_intervals']} (ratio={s['all_candidates']['cand_to_gold_ratio']:.2f}, nested={s['all_candidates']['nested_extra_intervals']}, derivs={s['all_candidates']['total_derivations']}, multi_d={s['all_candidates']['multi_derivation_intervals']})")
        print(f"  ROOT (maximal) : P={rc['precision']:.4f} R={rc['recall']:.4f} F1={rc['f1']:.4f} cands={s['root_only_maximal']['total_unique_intervals']} (ratio={s['root_only_maximal']['cand_to_gold_ratio']:.2f})")
        print(f"  Latency        : mean={s['latency']['mean_ms']:.2f}ms med={s['latency']['median_ms']:.2f}ms p95={s['latency']['p95_ms']:.2f}ms")
        for bn, bv in s["post_selection_baselines"].items():
            bb = bv["boundary"]
            print(f"  Baseline {bn:20s}: P={bb['precision']:.4f} R={bb['recall']:.4f} F1={bb['f1']:.4f} ratio={bv['spans_to_gold_ratio']:.2f}")


if __name__ == "__main__":
    main()
