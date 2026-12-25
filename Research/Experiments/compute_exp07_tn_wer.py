"""Post-process EXP-07 report.json to add symmetric TN-normalized ASR-CER/WER
(re-verbalizing digits emitted by Whisper's own Inverse Text Normalization using
UK-Rule-Based-TN v0.6.0, leaving gold_spoken untouched) plus exact Core/Ext/Neg
breakdown tables.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORT_PATH = REPO_ROOT / "Research/Experiments/runs/exp07_tts_signals/report.json"

sys.path.insert(0, str(REPO_ROOT / "Research/Methods/Own/uk-rule-based-tn"))
from tts_frontend.adapters.rule_based import RuleBasedAdapter  # noqa: E402
from tts_frontend.normalization import NormalizationConfig, TextNormalizationTool, EngineRegistry  # noqa: E402

APOSTROPHES = ("\u2019", "\u02bc", "\u2018", "`")


def norm_text(s: str) -> str:
    s = s.lower().replace("\u0301", "")
    for ch in APOSTROPHES:
        s = s.replace(ch, "'")
    s = re.sub(r"[^\w\s'а-яіїєґ]", " ", s, flags=re.U)
    return re.sub(r"\s+", " ", s).strip()


def edit_dist(a: Any, b: Any) -> int:
    n, m = len(a), len(b)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        curr = [i] + [0] * m
        ai = a[i - 1]
        for j in range(1, m + 1):
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (0 if ai == b[j - 1] else 1))
        prev = curr
    return prev[m]


def agg(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    return {
        "n": len(rows),
        "asr_cer_raw": round(sum(r["cer_dist"] for r in rows) / max(1, sum(r["cer_ref_len"] for r in rows)), 4),
        "asr_wer_raw": round(sum(r["wer_dist"] for r in rows) / max(1, sum(r["wer_ref_len"] for r in rows)), 4),
        "asr_cer_tn": round(sum(r["cer_tn_dist"] for r in rows) / max(1, sum(r["cer_ref_len"] for r in rows)), 4),
        "asr_wer_tn": round(sum(r["wer_tn_dist"] for r in rows) / max(1, sum(r["wer_ref_len"] for r in rows)), 4),
        "mean_dur_s": round(float(np.mean([r["duration_s"] for r in rows])), 3),
        "mean_rtf": round(float(np.mean([r["rtf"] for r in rows if r["rtf"] is not None])), 4),
        "mean_rms_dbfs": round(float(np.mean([r["rms_dbfs"] for r in rows])), 2),
        "mean_clip_ratio": round(float(np.mean([r["clip_ratio"] for r in rows])), 6),
        "mean_silence_ratio": round(float(np.mean([r["silence_ratio"] for r in rows])), 4),
        "total_dropped": sum(r["dropped"]["total"] for r in rows),
        "dropped_digits": sum(r["dropped"]["digits"] for r in rows),
        "dropped_latin": sum(r["dropped"]["latin"] for r in rows),
        "dropped_apos": sum(r["dropped"]["apos_typographic"] for r in rows),
        "dropped_u0301": sum(r["dropped"]["stress_u0301"] for r in rows),
        "digit_leak_asr": sum(1 for r in rows if re.search(r"\d", r["asr_text"])),
        "degenerate": sum(1 for r in rows if r["degenerate"]),
    }


def main() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    reg = EngineRegistry()
    reg.register(RuleBasedAdapter.engine_id, lambda: RuleBasedAdapter(source_revision="7991a515497782f7ddf88102d67c65a2287f1686"))
    tool = TextNormalizationTool(registry=reg)
    cfg = NormalizationConfig(engine="rule_based", default_language="uk")

    for r in report["all_rows"]:
        asr_raw = r["asr_text"]
        if re.search(r"\d", asr_raw):
            res = tool.normalize(asr_raw, config=cfg)
            asr_tn = res.normalized_text
        else:
            asr_tn = asr_raw
        r["asr_text_tn"] = asr_tn
        ref_n = norm_text(r["gold_spoken"])
        hyp_tn = norm_text(asr_tn)
        r["cer_tn_dist"] = edit_dist(ref_n, hyp_tn)
        r["wer_tn_dist"] = edit_dist(ref_n.split(), hyp_tn.split())

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in report["all_rows"]:
        grouped[f"{r['backend']}__{r['condition']}"].append(r)

    report["summary_tn"] = {k: agg(v) for k, v in grouped.items()}
    report["by_subset_tn"] = {
        k: {sub: agg([r for r in v if r["subset"] == sub]) for sub in ("core_pos", "core_neg", "ext_pos")}
        for k, v in grouped.items()
    }

    # Find best dramatic showcase (largest duration recovery or WER reduction)
    candidates = []
    by_id: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in report["all_rows"]:
        if r["backend"] == "piper_uk_medium":
            by_id[r["id"]][r["condition"]] = r
    for rid, m in by_id.items():
        if "raw_identity" not in m or "lilnorm_stress" not in m:
            continue
        raw = m["raw_identity"]
        ln = m["lilnorm_stress"]
        nm = m["nemo_uk_stress"]
        dur_gain = ln["duration_s"] - raw["duration_s"]
        wer_raw = raw["wer_tn_dist"] / max(1, raw["wer_ref_len"])
        wer_ln = ln["wer_tn_dist"] / max(1, ln["wer_ref_len"])
        candidates.append((wer_raw - wer_ln, dur_gain, rid, raw["subset"], raw["primary_class"], raw["input_text"], raw["gold_spoken"], raw["asr_text"], ln["asr_text"], nm["asr_text"], raw["duration_s"], ln["duration_s"], nm["duration_s"]))
    candidates.sort(reverse=True)
    report["top_showcases"] = [
        {
            "id": c[2], "subset": c[3], "primary_class": c[4],
            "delta_wer_tn": round(c[0], 3), "delta_dur_s": round(c[1], 3),
            "raw_text": c[5], "gold_spoken": c[6],
            "raw_asr": c[7], "lilnorm_asr": c[8], "nemo_asr": c[9],
            "raw_dur": c[10], "lilnorm_dur": c[11], "nemo_dur": c[12],
        }
        for c in candidates[:6]
    ]

    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== SUMMARY (RAW + TN-normalized ASR-WER/CER) ===")
    for k, v in report["summary_tn"].items():
        print(f"  {k}: n={v['n']} dur={v['mean_dur_s']}s rtf={v['mean_rtf']} drop={v['total_dropped']} (dig={v['dropped_digits']},lat={v['dropped_latin']}) CER_raw={v['asr_cer_raw']} WER_raw={v['asr_wer_raw']} CER_tn={v['asr_cer_tn']} WER_tn={v['asr_wer_tn']} dig_leak={v['digit_leak_asr']}")
    print("\n=== BY SUBSET (WER_tn / CER_tn) ===")
    for k, subs in report["by_subset_tn"].items():
        parts = [f"{s}: WER_tn={v['asr_wer_tn']} CER_tn={v['asr_cer_tn']} dur={v['mean_dur_s']}s drop={v['total_dropped']}" for s, v in subs.items() if v]
        print(f"  {k} | " + " | ".join(parts))
    print("\n=== TOP SHOWCASES (Piper) ===")
    for sc in report["top_showcases"][:5]:
        print(" ", sc["id"], sc["primary_class"], f"ΔWER_tn={sc['delta_wer_tn']:+.3f} Δdur={sc['delta_dur_s']:+.2f}s |", sc["raw_text"], "->", sc["raw_asr"], "VS", sc["lilnorm_asr"])


if __name__ == "__main__":
    main()
