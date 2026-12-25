"""Pure-stdlib metrics, Levenshtein distances, bootstrap, and taxonomy helpers.

Implements formulas (4.1)-(4.19) from Chapter 4.2 of the dissertation and reads
locked protocol constants from Research/Data/Specifications/pre_test_protocol_v1.json.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

WS_RUN = re.compile(r"\s+")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(obj: object) -> str:
    payload = json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return sha256_text(payload)


def rss_to_mib(ru_maxrss: int) -> float:
    """Convert resource.getrusage().ru_maxrss to MiB (bytes on macOS, KiB on Linux)."""
    if sys.platform == "darwin":
        return ru_maxrss / (1024 * 1024)
    return ru_maxrss / 1024


def normalize_text(text: str) -> str:
    """Formula (4.6): NFC, collapse whitespace runs to ASCII space, strip ends.

    Preserves case, punctuation, and apostrophes.
    """
    return WS_RUN.sub(" ", unicodedata.normalize("NFC", text)).strip()


def reconstruct_reference(text: str, spans: Sequence[dict], target_index: int = 0) -> str:
    """Formula (4.1): apply right-to-left replacements using Unicode code-point offsets."""
    ordered = sorted(spans, key=lambda s: (s["start"], s["end"]))
    out = text
    for prev, curr in zip(ordered, ordered[1:]):
        if prev["end"] > curr["start"]:
            raise ValueError(f"Overlapping spans: {prev} and {curr}")
    for sp in reversed(ordered):
        start, end = sp["start"], sp["end"]
        if not (0 <= start < end <= len(text)):
            raise ValueError(f"Out-of-range span [{start}, {end}) for len={len(text)}")
        targets = sp["targets"]
        idx = target_index if target_index < len(targets) else 0
        out = out[:start] + targets[idx]["text"] + out[end:]
    return out


def levenshtein_distance(ref: Sequence, hyp: Sequence) -> int:
    """Exact minimum edit distance (substitutions + deletions + insertions)."""
    if ref == hyp:
        return 0
    n, m = len(ref), len(hyp)
    if n == 0:
        return m
    if m == 0:
        return n
    if n < m:
        ref, hyp = hyp, ref
        n, m = m, n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        ri = ref[i - 1]
        curr = [i] + [0] * m
        for j in range(1, m + 1):
            cost = 0 if ri == hyp[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[m]


def wer_counts(ref: str, hyp: str) -> tuple[int, int]:
    """Whitespace-tokenized word edit distance and reference length."""
    r = ref.split()
    h = hyp.split()
    return levenshtein_distance(r, h), len(r)


def cer_counts(ref: str, hyp: str) -> tuple[int, int]:
    """Unicode code-point edit distance and reference length."""
    return levenshtein_distance(ref, hyp), len(ref)


def safe_ratio(num: int | float, den: int | float) -> float | None:
    return (num / den) if den else None


def prf1(tp: int, fp: int, fn: int) -> dict[str, float | int | None]:
    """Formula (4.2): micro Precision, Recall, F1 with zero-denominator handling."""
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": safe_ratio(tp, tp + fp),
        "recall": safe_ratio(tp, tp + fn),
        "f1": safe_ratio(2 * tp, 2 * tp + fp + fn),
    }


def quantile(values: Sequence[float], q: float) -> float | None:
    """Linear-interpolated quantile (type 7, matching NumPy default)."""
    if not values:
        return None
    if not 0.0 <= q <= 1.0:
        raise ValueError(f"q must be in [0, 1], got {q}")
    s = sorted(values)
    if len(s) == 1:
        return float(s[0])
    pos = q * (len(s) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(s[lo])
    frac = pos - lo
    return float(s[lo] + frac * (s[hi] - s[lo]))


def latency_summary(values_ms: Sequence[float]) -> dict[str, float | int | None]:
    """Formula (4.13) + median/p95/min/max."""
    if not values_ms:
        return {
            "count": 0,
            "mean_ms": None,
            "median_ms": None,
            "p95_ms": None,
            "min_ms": None,
            "max_ms": None,
        }
    return {
        "count": len(values_ms),
        "mean_ms": sum(values_ms) / len(values_ms),
        "median_ms": quantile(values_ms, 0.5),
        "p95_ms": quantile(values_ms, 0.95),
        "min_ms": min(values_ms),
        "max_ms": max(values_ms),
    }


def speedup_summary(base_ms: float | None, opt_ms: float | None) -> dict[str, float | None]:
    """Formula (4.16): speedup S = T0 / T1 and delta_T = 100 * (T0 - T1) / T0."""
    if base_ms is None or opt_ms is None or base_ms <= 0 or opt_ms <= 0:
        return {"speedup": None, "latency_reduction_pct": None}
    return {
        "speedup": base_ms / opt_ms,
        "latency_reduction_pct": 100.0 * (base_ms - opt_ms) / base_ms,
    }


def macro_average(class_values: dict[str, float | None]) -> tuple[float | None, list[str]]:
    """Formula (4.18): macro average over defined classes C*."""
    defined = [(c, v) for c, v in sorted(class_values.items()) if v is not None]
    if not defined:
        return None, []
    return sum(v for _, v in defined) / len(defined), [c for c, _ in defined]


def paired_group_bootstrap_diff(
    group_ids: Sequence[str],
    base_num: Sequence[float],
    base_den: Sequence[float],
    cand_num: Sequence[float],
    cand_den: Sequence[float],
    *,
    resamples: int = 10000,
    ci: float = 0.95,
    seed: int = 42,
) -> dict[str, float | int | None]:
    """Paired group bootstrap CI for (cand_num/cand_den - base_num/base_den).

    Supports both EM (num in {0, 1}, den = 1) and micro WER/CER (num = edits, den = len).
    Same resampled groups are applied simultaneously to both methods.
    """
    if not (len(group_ids) == len(base_num) == len(base_den) == len(cand_num) == len(cand_den)):
        raise ValueError("Mismatched sequence lengths in paired_group_bootstrap_diff")
    if not group_ids:
        return {
            "point_diff": None,
            "ci_low": None,
            "ci_high": None,
            "n_records": 0,
            "n_groups": 0,
            "valid_resamples": 0,
            "skipped_resamples": 0,
        }

    # Aggregate numerators/denominators per group once for speed.
    g_bn: dict[str, float] = {}
    g_bd: dict[str, float] = {}
    g_cn: dict[str, float] = {}
    g_cd: dict[str, float] = {}
    for gid, bn, bd, cn, cd in zip(group_ids, base_num, base_den, cand_num, cand_den):
        g_bn[gid] = g_bn.get(gid, 0.0) + bn
        g_bd[gid] = g_bd.get(gid, 0.0) + bd
        g_cn[gid] = g_cn.get(gid, 0.0) + cn
        g_cd[gid] = g_cd.get(gid, 0.0) + cd

    keys = sorted(g_bn)
    n_g = len(keys)
    tot_bd = sum(g_bd[k] for k in keys)
    tot_cd = sum(g_cd[k] for k in keys)
    point = (
        (sum(g_cn[k] for k in keys) / tot_cd) - (sum(g_bn[k] for k in keys) / tot_bd)
        if (tot_bd > 0 and tot_cd > 0)
        else None
    )

    rng = random.Random(seed)
    bn_arr = [g_bn[k] for k in keys]
    bd_arr = [g_bd[k] for k in keys]
    cn_arr = [g_cn[k] for k in keys]
    cd_arr = [g_cd[k] for k in keys]

    diffs: list[float] = []
    skipped = 0
    for _ in range(resamples):
        idxs = rng.choices(range(n_g), k=n_g)
        counts = Counter(idxs)
        s_bn = s_bd = s_cn = s_cd = 0.0
        for i, w in counts.items():
            s_bn += w * bn_arr[i]
            s_bd += w * bd_arr[i]
            s_cn += w * cn_arr[i]
            s_cd += w * cd_arr[i]
        if s_bd > 0 and s_cd > 0:
            diffs.append((s_cn / s_cd) - (s_bn / s_bd))
        else:
            skipped += 1

    alpha = (1.0 - ci) / 2.0
    return {
        "point_diff": point,
        "ci_low": quantile(diffs, alpha) if diffs else None,
        "ci_high": quantile(diffs, 1.0 - alpha) if diffs else None,
        "n_records": len(group_ids),
        "n_groups": n_g,
        "valid_resamples": len(diffs),
        "skipped_resamples": skipped,
        "confidence_level": ci,
        "seed": seed,
    }


def load_protocol(protocol_path: Path) -> dict:
    return json.loads(protocol_path.read_text(encoding="utf-8"))


def map_engine_class(
    engine_key: str,
    raw_class: str | None,
    taxonomy_mapping: dict,
    *,
    profile: str,
) -> tuple[str | None, str]:
    """Map an engine's predicted class label to the dissertation specification.

    Returns (mapped_class, status) where status in:
    'direct_1_to_1', 'many_to_1', 'partial', 'unmapped', 'missing'.
    """
    if not raw_class:
        return None, "missing"
    if engine_key.startswith("lilnormalizer"):
        inv_core = {v: k for k, v in taxonomy_mapping["core_direct_1_to_1"].items()}
        if raw_class in inv_core:
            return inv_core[raw_class], "direct_1_to_1"
        if profile == "extension":
            for spec_cls, info in taxonomy_mapping["extension_additional"].items():
                if raw_class in info["mapped_to"]:
                    return spec_cls, info["status"]
        for spec_cls, info in taxonomy_mapping["core_partial_or_unmapped"].items():
            if info["mapped_to"] == raw_class:
                return spec_cls, info["status"]
        return raw_class, "unmapped"
    return raw_class, "direct_1_to_1"


def extract_predicted_spans(engine_key: str, record: dict) -> list[dict]:
    """Normalize span diagnostics across engines for component/class metrics."""
    raw_spans = record.get("spans") or []
    out: list[dict] = []
    for sp in raw_spans:
        start = sp.get("start")
        end = sp.get("end")
        if type(start) is not int or type(end) is not int:
            continue
        cls = sp.get("class") or sp.get("semiotic_class")
        if not cls and sp.get("rule_id"):
            cls = str(sp["rule_id"]).split(".")[0]
        replacement = sp.get("replacement")
        if replacement is None:
            replacement = sp.get("norm")
        status = sp.get("status")
        out.append(
            {
                "start": start,
                "end": end,
                "raw_class": cls,
                "replacement": replacement,
                "status": status,
            }
        )
    return out


def verify_sha256sums(dataset_root: Path) -> tuple[int, list[str]]:
    """Verify every entry inside dataset_root/SHA256SUMS."""
    sums_path = dataset_root / "SHA256SUMS"
    ok = 0
    failures: list[str] = []
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split(None, 1)
        target = dataset_root / rel.lstrip("*")
        if not target.is_file():
            failures.append(f"MISSING: {rel}")
            continue
        got = sha256_file(target)
        if got == expected:
            ok += 1
        else:
            failures.append(f"MISMATCH: {rel} (got {got}, expected {expected})")
    return ok, failures


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
