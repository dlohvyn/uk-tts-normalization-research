"""Post-hoc blind evaluator for EXP-02, EXP-03, and EXP-04.

Reads saved blind predictions (predictions.jsonl) and run summaries
(run_summary.json), verifies dataset IDs against pre_test_protocol_v1.json,
joins ground-truth references AFTER inference, and emits report.json + report.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

EXPERIMENTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXPERIMENTS_DIR.parents[1]
sys.path.insert(0, str(EXPERIMENTS_DIR))

from metrics import (  # noqa: E402
    cer_counts,
    extract_predicted_spans,
    latency_summary,
    load_jsonl,
    load_protocol,
    macro_average,
    map_engine_class,
    normalize_text,
    paired_group_bootstrap_diff,
    prf1,
    reconstruct_reference,
    safe_ratio,
    speedup_summary,
    wer_counts,
)


def _load_split_references(dataset_root: Path, split: str) -> tuple[list[dict], str]:
    """Load unified reference rows keyed by blind input id.

    Returns (rows, profile) where profile is 'core' or 'extension'.
    """
    if split in ("core_text_only", "core_metadata_aware"):
        mode = "text-only" if split == "core_text_only" else "metadata-aware"
        refs = load_jsonl(dataset_root / f"standard-core/test/{mode}/references.jsonl")
        inputs = {r["id"]: r for r in load_jsonl(dataset_root / f"standard-core/test/{mode}/inputs.jsonl")}
        full_records: dict[str, dict] = {}
        for fn in ("natural.jsonl", "targeted.jsonl", "supplement.jsonl", "controls.jsonl"):
            for rec in load_jsonl(dataset_root / f"standard-core/test/records/{fn}"):
                full_records[rec["id"]] = rec
        unified = []
        for r in refs:
            full = full_records[r["original_id"]]
            src = full.get("source") or {}
            inp = inputs[r["id"]]
            eff_group = src.get("split_group_id") or r.get("group_id") or r["original_id"]
            spans = full.get("spans") or []
            unified.append(
                {
                    "id": r["id"],
                    "input_text": inp["text"],
                    "locks": inp.get("locks") or [],
                    "reference_text": r["reference_text"],
                    "cohort": r["cohort"],
                    "group_id": eff_group,
                    "annotation_status": src.get("annotation_status", "absent"),
                    "spans": spans,
                    "alt_compatible_refs": None,  # Core TEST has 0 multi-target spans.
                    "multi_target_span_count": sum(1 for sp in spans if len(sp.get("targets", [])) > 1),
                }
            )
        return unified, "core"

    if split == "extension_test":
        recs = load_jsonl(dataset_root / "standard-extension/test/records.jsonl")
        unified = []
        for r in recs:
            src = r.get("source") or {}
            spans = r.get("spans") or []
            primary = reconstruct_reference(r["text"], spans, target_index=0)
            multi_spans = [i for i, sp in enumerate(spans) if len(sp.get("targets", [])) > 1]
            # Strictly avoid unverified Cartesian products when >=2 spans have alternatives.
            alt_refs: list[str] | None = None
            if len(multi_spans) == 0:
                alt_refs = [primary]
            elif len(multi_spans) == 1:
                idx = multi_spans[0]
                alt_refs = [reconstruct_reference(r["text"], spans, target_index=0)]
                sp = spans[idx]
                for t_i in range(1, len(sp["targets"])):
                    alt_spans = list(spans)
                    alt_spans[idx] = {**sp, "targets": [sp["targets"][t_i]]}
                    alt_refs.append(reconstruct_reference(r["text"], alt_spans, target_index=0))
            eff_group = src.get("split_group_id") or r["id"]
            kind = src.get("kind", "unknown")
            cohort = "natural" if "natural" in kind else ("negative" if not spans else "targeted")
            unified.append(
                {
                    "id": r["id"],
                    "input_text": r["text"],
                    "locks": [],
                    "reference_text": primary,
                    "cohort": cohort,
                    "group_id": eff_group,
                    "annotation_status": src.get("annotation_status", "absent"),
                    "spans": spans,
                    "alt_compatible_refs": alt_refs,
                    "multi_target_span_count": len(multi_spans),
                }
            )
        return unified, "extension"

    raise ValueError(f"Unsupported split: {split}")


def _evaluate_predictions(
    config_id: str,
    predictions: list[dict],
    ref_by_id: dict[str, dict],
    profile: str,
    taxonomy_mapping: dict,
) -> dict[str, Any]:
    """Evaluate one configuration's predictions against matched reference rows."""
    n = len(predictions)
    em_hits = 0
    em_norm_hits = 0
    em_alt_hits = 0
    em_alt_den = 0
    em_alt_skipped_multi = 0
    failures = 0
    partial_count = 0
    wer_edits = 0
    wer_len = 0
    cer_edits = 0
    cer_len = 0
    neg_total = 0
    neg_changed = 0
    neg_ok = 0
    lock_records_total = 0
    lock_records_preserved = 0
    lock_spans_total = 0
    lock_spans_preserved = 0

    b_tp = b_fp = b_fn = 0
    cls_counts: dict[str, Counter] = defaultdict(Counter)
    acc_class_num = 0
    acc_class_den = 0
    acc_span_num = 0
    acc_span_den = 0
    span_available = False

    cohort_stats: dict[str, Counter] = defaultdict(Counter)
    status_stats: dict[str, Counter] = defaultdict(Counter)

    per_record: list[dict] = []
    for pred in predictions:
        ref = ref_by_id[pred["id"]]
        gold_text = ref["reference_text"]
        inp_text = ref["input_text"]
        cohort = ref["cohort"]
        astat = ref["annotation_status"]
        hyp_text = pred.get("text")
        is_err = hyp_text is None or pred.get("status") == "error"
        is_partial = pred.get("status") == "partial"
        if is_partial:
            partial_count += 1

        if is_err:
            failures += 1
            em = 0
            em_norm = 0
            em_alt_hit = 0 if ref["alt_compatible_refs"] is not None else None
            w_ed = w_ln = c_ed = c_ln = None
        else:
            em = int(hyp_text == gold_text)
            em_norm = int(normalize_text(hyp_text) == normalize_text(gold_text))
            if ref["alt_compatible_refs"] is not None:
                em_alt_hit = int(hyp_text in ref["alt_compatible_refs"])
            elif ref["multi_target_span_count"] == 0:
                em_alt_hit = em
            else:
                em_alt_hit = None
            w_ed, w_ln = wer_counts(gold_text, hyp_text)
            c_ed, c_ln = cer_counts(gold_text, hyp_text)
            wer_edits += w_ed
            wer_len += w_ln
            cer_edits += c_ed
            cer_len += c_ln

        em_hits += em
        em_norm_hits += em_norm
        if em_alt_hit is not None:
            em_alt_hits += em_alt_hit
            em_alt_den += 1
        else:
            em_alt_skipped_multi += 1

        cohort_stats[cohort]["n"] += 1
        cohort_stats[cohort]["em"] += em
        cohort_stats[cohort]["em_norm"] += em_norm
        cohort_stats[cohort]["failures"] += int(is_err)
        cohort_stats[cohort]["partial"] += int(is_partial)

        status_stats[astat]["n"] += 1
        status_stats[astat]["em"] += em
        status_stats[astat]["failures"] += int(is_err)

        # Negative preservation (FPR_clean) for rows with no spans.
        if not ref["spans"]:
            neg_total += 1
            if not is_err:
                neg_ok += 1
                if hyp_text != inp_text:
                    neg_changed += 1

        # Metadata-aware lock checks (substring preservation check when full text is non-verbatim).
        if ref["locks"]:
            lock_records_total += 1
            all_ok = not is_err
            for lk in ref["locks"]:
                lock_spans_total += 1
                surf = inp_text[lk["start"] : lk["end"]]
                if not is_err and (hyp_text == inp_text or surf in hyp_text):
                    lock_spans_preserved += 1
                else:
                    all_ok = False
            if all_ok:
                lock_records_preserved += 1

        # Optional span/class metrics when engine exposes native spans.
        pred_spans = extract_predicted_spans(config_id, pred)
        if pred_spans:
            span_available = True
        if pred_spans or (ref["spans"] and config_id.startswith(("rule_based", "lilnormalizer", "custom_cascade"))):
            gold_spans = ref["spans"]
            gold_bounds = {(s["start"], s["end"]): s for s in gold_spans}
            # Include only resolved spans (or all predicted spans for engines without status).
            active_preds = [
                p for p in pred_spans if p["status"] not in ("unresolved", "protected")
            ]
            pred_bounds = {(p["start"], p["end"]): p for p in active_preds}
            g_keys = set(gold_bounds)
            p_keys = set(pred_bounds)
            b_tp += len(g_keys & p_keys)
            b_fp += len(p_keys - g_keys)
            b_fn += len(g_keys - p_keys)

            for key, gsp in gold_bounds.items():
                gc = gsp["class"]
                target_texts = [t["text"] for t in gsp.get("targets", [])]
                if key in pred_bounds:
                    psp = pred_bounds[key]
                    mapped_cls, map_status = map_engine_class(
                        config_id, psp["raw_class"], taxonomy_mapping, profile=profile
                    )
                    if map_status == "direct_1_to_1" or not config_id.startswith("lilnormalizer"):
                        acc_class_den += 1
                        if mapped_cls == gc:
                            acc_class_num += 1
                            cls_counts[gc]["tp"] += 1
                        else:
                            cls_counts[gc]["fn"] += 1
                    else:
                        cls_counts[gc]["non_comparable_pred"] += 1
                    acc_span_den += 1
                    if psp["replacement"] is not None and psp["replacement"] in target_texts:
                        acc_span_num += 1
                else:
                    cls_counts[gc]["fn"] += 1
            for key, psp in pred_bounds.items():
                if key not in gold_bounds:
                    mapped_cls, _ = map_engine_class(
                        config_id, psp["raw_class"], taxonomy_mapping, profile=profile
                    )
                    if mapped_cls:
                        cls_counts[mapped_cls]["fp"] += 1

        per_record.append(
            {
                "id": pred["id"],
                "group_id": ref["group_id"],
                "cohort": cohort,
                "annotation_status": astat,
                "em": em,
                "em_norm": em_norm,
                "wer_edits": w_ed,
                "wer_len": w_ln,
                "cer_edits": c_ed,
                "cer_len": c_ln,
                "output_sha256": pred.get("output_sha256"),
                "decision_sha256": pred.get("decision_sha256"),
            }
        )

    out: dict[str, Any] = {
        "config_id": config_id,
        "records": n,
        "failures": failures,
        "failure_rate": safe_ratio(failures, n),
        "partial_count": partial_count,
        "partial_rate": safe_ratio(partial_count, n),
        "em": safe_ratio(em_hits, n),
        "em_hits": em_hits,
        "em_norm": safe_ratio(em_norm_hits, n),
        "em_norm_hits": em_norm_hits,
        "em_alt": safe_ratio(em_alt_hits, em_alt_den),
        "em_alt_hits": em_alt_hits,
        "em_alt_den": em_alt_den,
        "em_alt_skipped_ge2_multi": em_alt_skipped_multi,
        "wer": safe_ratio(wer_edits, wer_len),
        "wer_edits": wer_edits,
        "wer_len": wer_len,
        "cer": safe_ratio(cer_edits, cer_len),
        "cer_edits": cer_edits,
        "cer_len": cer_len,
        "fpr_clean": safe_ratio(neg_changed, neg_ok),
        "neg_total": neg_total,
        "neg_evaluated": neg_ok,
        "neg_changed": neg_changed,
        "cohorts": {
            c: {
                "n": st["n"],
                "em": safe_ratio(st["em"], st["n"]),
                "em_norm": safe_ratio(st["em_norm"], st["n"]),
                "failures": st["failures"],
                "partial": st["partial"],
            }
            for c, st in sorted(cohort_stats.items())
        },
        "by_annotation_status": {
            s: {"n": st["n"], "em": safe_ratio(st["em"], st["n"]), "failures": st["failures"]}
            for s, st in sorted(status_stats.items())
        },
    }
    if lock_records_total:
        out["locks"] = {
            "records_total": lock_records_total,
            "records_preserved": lock_records_preserved,
            "record_rate": safe_ratio(lock_records_preserved, lock_records_total),
            "spans_total": lock_spans_total,
            "spans_preserved": lock_spans_preserved,
            "span_rate": safe_ratio(lock_spans_preserved, lock_spans_total),
        }
    if span_available:
        class_metrics = {c: prf1(st["tp"], st["fp"], st["fn"]) for c, st in sorted(cls_counts.items())}
        macro_f1, macro_classes = macro_average({c: m["f1"] for c, m in class_metrics.items()})
        out["span_metrics"] = {
            "boundary": prf1(b_tp, b_fp, b_fn),
            "acc_class_on_matched": safe_ratio(acc_class_num, acc_class_den),
            "acc_class_den": acc_class_den,
            "acc_span_on_matched": safe_ratio(acc_span_num, acc_span_den),
            "acc_span_den": acc_span_den,
            "class_macro_f1": macro_f1,
            "class_macro_classes": macro_classes,
            "per_class": class_metrics,
        }
    return {"summary": out, "per_record": per_record}


def _summarize_perf(run_summary: dict, init_records: list[dict]) -> dict[str, Any]:
    all_lat: list[float] = []
    pass_q_rec = []
    pass_q_char = []
    for p in run_summary.get("passes", []):
        all_lat.extend(p.get("latencies_ms") or [])
        if p.get("q_rec_per_s") is not None:
            pass_q_rec.append(p["q_rec_per_s"])
        if p.get("q_char_per_s") is not None:
            pass_q_char.append(p["q_char_per_s"])
    init_times = [r["init_seconds"] for r in init_records] if init_records else [run_summary["init_seconds"]]
    init_rss = [r["init_peak_rss_mib"] for r in init_records] if init_records else [run_summary["init_peak_rss_mib"]]
    return {
        "init_runs": len(init_times),
        "init_seconds_mean": sum(init_times) / len(init_times),
        "init_seconds_all": init_times,
        "init_peak_rss_mib_max": max(init_rss),
        "run_peak_rss_mib": run_summary["peak_rss_mib"],
        "children_peak_rss_mib": run_summary.get("children_peak_rss_mib"),
        "effective_peak_rss_mib": (
            run_summary["children_peak_rss_mib"]
            if run_summary.get("children_peak_rss_mib") is not None
            else run_summary["peak_rss_mib"]
        ),
        "warmup_passes": run_summary["warmup_passes"],
        "measured_passes": run_summary["measured_passes"],
        "latency": latency_summary(all_lat),
        "q_rec_per_s_mean": safe_ratio(sum(pass_q_rec), len(pass_q_rec)),
        "q_char_per_s_mean": safe_ratio(sum(pass_q_char), len(pass_q_char)),
    }


def _compare_pair_outputs(base_recs: list[dict], cand_recs: list[dict]) -> dict[str, Any]:
    if [r["id"] for r in base_recs] != [r["id"] for r in cand_recs]:
        return {"comparable": False, "reason": "id_order_mismatch"}
    out_mismatch = sum(1 for a, b in zip(base_recs, cand_recs) if a["output_sha256"] != b["output_sha256"])
    dec_pairs = [
        (a["decision_sha256"], b["decision_sha256"])
        for a, b in zip(base_recs, cand_recs)
        if a["decision_sha256"] is not None or b["decision_sha256"] is not None
    ]
    dec_mismatch = sum(1 for x, y in dec_pairs if x != y)
    return {
        "comparable": True,
        "records": len(base_recs),
        "output_mismatches": out_mismatch,
        "decision_pairs": len(dec_pairs),
        "decision_mismatches": dec_mismatch,
        "exact_output_equivalence": out_mismatch == 0,
    }


def _fmt(val: float | None, digits: int = 4) -> str:
    return "N/A" if val is None else f"{val:.{digits}f}"


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Evaluation Report — {report['run_dir']}",
        "",
        f"- **Protocol:** `{report['protocol_id']}` (dataset `{report['dataset_revision'][:8]}`)",
        f"- **Split:** `{report['split']}` ({report['evaluated_records']} records)",
        f"- **Bootstrap:** {report['bootstrap']['resamples']} resamples, CI {int(report['bootstrap']['ci']*100)}%, seed `{report['bootstrap']['seed']}`",
        "",
        "## Quality Metrics (EXP-02)",
        "",
        "| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cid, c in report["configs"].items():
        q = c["quality"]
        lines.append(
            f"| `{cid}` | {q['records']} | {_fmt(q['em'])} | {_fmt(q['em_norm'])} | {_fmt(q['em_alt'])} "
            f"| {_fmt(q['wer'])} | {_fmt(q['cer'])} | {_fmt(q['fpr_clean'])} "
            f"| {q['partial_count']} | {q['failures']} |"
        )
    if report["configs"] and any("locks" in c["quality"] for c in report["configs"].values()):
        lines += [
            "",
            "## Lock Preservation (metadata-aware)",
            "",
            "| Config | Records Preserved | Record Rate | Spans Preserved | Span Rate |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for cid, c in report["configs"].items():
            lk = c["quality"].get("locks")
            if lk:
                lines.append(
                    f"| `{cid}` | {lk['records_preserved']}/{lk['records_total']} | {_fmt(lk['record_rate'])} "
                    f"| {lk['spans_preserved']}/{lk['spans_total']} | {_fmt(lk['span_rate'])} |"
                )

    lines += [
        "",
        "## Computational Efficiency (EXP-04)",
        "",
        "| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cid, c in report["configs"].items():
        p = c["performance"]
        lat = p["latency"]
        lines.append(
            f"| `{cid}` | {_fmt(p['init_seconds_mean'], 3)} | {_fmt(lat['mean_ms'], 2)} "
            f"| {_fmt(lat['median_ms'], 2)} | {_fmt(lat['p95_ms'], 2)} "
            f"| {_fmt(p['q_rec_per_s_mean'], 1)} | {_fmt(p['q_char_per_s_mean'], 0)} "
            f"| {_fmt(p['effective_peak_rss_mib'], 1)} |"
        )

    if report["paired_comparisons"]:
        lines += [
            "",
            "## Paired Comparisons & Equivalence (EXP-03 / EXP-04)",
            "",
            "| Base → Candidate | ΔEM | 95% CI | Output Mismatches | Speedup | ΔT (%) |",
            "| --- | ---: | :---: | ---: | ---: | ---: |",
        ]
        for pair in report["paired_comparisons"]:
            b = pair["em_bootstrap"]
            ci_str = f"[{_fmt(b['ci_low'])}, {_fmt(b['ci_high'])}]"
            eq = pair["output_equivalence"]
            sp = pair["speedup"]
            sp_str = f"{sp['speedup']:.2f}x" if sp["speedup"] is not None else "N/A"
            dt_str = f"{sp['latency_reduction_pct']:.1f}%" if sp["latency_reduction_pct"] is not None else "N/A"
            lines.append(
                f"| `{pair['base']}` → `{pair['candidate']}` | {_fmt(b['point_diff'])} | {ci_str} "
                f"| {eq.get('output_mismatches', 'N/A')} | {sp_str} | {dt_str} |"
            )
    return "\n".join(lines) + "\n"


def evaluate_run_dir(
    run_dir: Path,
    split: str,
    protocol_path: Path,
    *,
    pairs: list[tuple[str, str]] | None = None,
    resamples_override: int | None = None,
) -> dict[str, Any]:
    proto = load_protocol(protocol_path)
    ds_root = REPO_ROOT / proto["dataset"]["repository"]
    refs, profile = _load_split_references(ds_root, split)
    ref_by_id = {r["id"]: r for r in refs}

    boot_cfg = proto["statistics"]["bootstrap"]
    resamples = resamples_override if resamples_override is not None else boot_cfg["resamples"]
    ci = boot_cfg["confidence_level"]
    seed = boot_cfg["seed"]

    configs_out: dict[str, Any] = {}
    per_record_by_cfg: dict[str, list[dict]] = {}
    for cfg_dir in sorted(p for p in run_dir.iterdir() if p.is_dir()):
        sum_file = cfg_dir / "run_summary.json"
        pred_file = cfg_dir / "predictions.jsonl"
        if not (sum_file.is_file() and pred_file.is_file()):
            continue
        run_sum = json.loads(sum_file.read_text(encoding="utf-8"))
        preds = load_jsonl(pred_file)
        ev = _evaluate_predictions(
            run_sum["config_id"], preds, ref_by_id, profile, proto["taxonomy_mapping"]
        )
        inits = []
        init_dir = cfg_dir / "inits"
        if init_dir.is_dir():
            for ip in sorted(init_dir.glob("*/init_result.json")):
                inits.append(json.loads(ip.read_text(encoding="utf-8")))
        perf = _summarize_perf(run_sum, inits)
        configs_out[run_sum["config_id"]] = {
            "quality": ev["summary"],
            "performance": perf,
            "engine_meta": run_sum.get("engine_meta"),
            "env": run_sum.get("env"),
            "predictions_sha256": run_sum.get("predictions_sha256"),
        }
        per_record_by_cfg[run_sum["config_id"]] = ev["per_record"]

    # Build paired comparisons (default: planned EXP-03/04 pairs when both exist, else vs identity).
    default_pairs = pairs or [
        ("identity", "rule_based"),
        ("identity", "nemo_uk_deterministic_routed"),
        ("identity", "nemo_uk_rules"),
        ("nemo_uk_deterministic_routed", "nemo_uk_rules"),
        ("nemo_uk_rules", "nemo_uk_hybrid_pll"),
        ("nemo_uk_hybrid_spacy_pll_none", "nemo_uk_hybrid_spacy_pll"),
        ("nemo_uk_hybrid_spacy_pll", "nemo_uk_hybrid_spacy_pll_h2d"),
        ("nemo_uk_hybrid_spacy_pll_h2d", "nemo_uk_hybrid_spacy_pll_h2e"),
        ("nemo_uk_hybrid_spacy_pll", "lilnormalizer_uk_v10"),
        ("nemo_uk_hybrid_spacy_pll", "gemma_3_270m_uk_verbalizer"),
    ]
    paired_out = []
    for base_id, cand_id in default_pairs:
        if base_id not in per_record_by_cfg or cand_id not in per_record_by_cfg:
            continue
        br = per_record_by_cfg[base_id]
        cr = per_record_by_cfg[cand_id]
        if [r["id"] for r in br] != [r["id"] for r in cr]:
            continue
        boot = paired_group_bootstrap_diff(
            [r["group_id"] for r in br],
            [r["em"] for r in br],
            [1.0] * len(br),
            [r["em"] for r in cr],
            [1.0] * len(cr),
            resamples=resamples,
            ci=ci,
            seed=seed,
        )
        eq = _compare_pair_outputs(br, cr)
        sp = (
            {"speedup": None, "latency_reduction_pct": None}
            if base_id == "identity"
            else speedup_summary(
                configs_out[base_id]["performance"]["latency"]["mean_ms"],
                configs_out[cand_id]["performance"]["latency"]["mean_ms"],
            )
        )
        paired_out.append(
            {
                "base": base_id,
                "candidate": cand_id,
                "em_bootstrap": boot,
                "output_equivalence": eq,
                "speedup": sp,
            }
        )

    evaluated_counts = {len(v) for v in per_record_by_cfg.values()}
    report = {
        "protocol_id": proto["protocol_id"],
        "dataset_revision": proto["dataset"]["revision"],
        "run_dir": str(run_dir),
        "split": split,
        "evaluated_records": next(iter(evaluated_counts)) if len(evaluated_counts) == 1 else sorted(evaluated_counts),
        "bootstrap": {"resamples": resamples, "ci": ci, "seed": seed},
        "configs": configs_out,
        "paired_comparisons": paired_out,
    }
    (run_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (run_dir / "report.md").write_text(_render_markdown(report), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument(
        "--split",
        required=True,
        choices=("core_text_only", "core_metadata_aware", "extension_test"),
    )
    parser.add_argument(
        "--protocol",
        type=Path,
        default=REPO_ROOT / "Research/Data/Specifications/pre_test_protocol_v1.json",
    )
    parser.add_argument("--bootstrap-resamples", type=int)
    args = parser.parse_args()
    report = evaluate_run_dir(
        args.run_dir, args.split, args.protocol, resamples_override=args.bootstrap_resamples
    )
    print(f"Wrote {args.run_dir / 'report.json'} and {args.run_dir / 'report.md'}")
    for cid, c in report["configs"].items():
        q = c["quality"]
        print(
            f"  {cid}: N={q['records']} EM={_fmt(q['em'])} WER={_fmt(q['wer'])} "
            f"CER={_fmt(q['cer'])} partial={q['partial_count']} err={q['failures']}"
        )


if __name__ == "__main__":
    main()
