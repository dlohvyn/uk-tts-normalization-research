"""End-to-end TTS Frontend Pipeline performance benchmark (cold init, warm per-stage
breakdown, total latency/P95, throughput, Peak RSS, and verified IPA extraction).

Each pipeline chain runs in its own isolated Python subprocess so Peak RSS and
cold startup timings are never contaminated by previously loaded models.

Usage (from repo root, after `source Research/Experiments/env.sh`):
    "$TTS_PY" Research/Experiments/run_pipeline_benchmark.py \
        --limit 1100 --warmup-records 20 --measured-passes 1
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import resource
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "Research/Experiments"))

from metrics import latency_summary, load_jsonl, rss_to_mib  # noqa: E402

STAGE_NAMES = ("preprocessing", "analysis", "normalization", "stress_marking", "phonemization")

CHAIN_SPECS: dict[str, dict[str, Any]] = {
    "rule_based_dict_ukr": {
        "label": "Stanza → Rule-Based → UkrWordStress → UkrPhonemizer",
        "tn_id": "rule_based",
        "tn_opts": {},
        "st_id": "ukrainian_word_stress",
        "g2p_id": "ukrainian_phonemizer",
        "has_child_worker": False,
    },
    "nemo_h2e_lil_ukr": {
        "label": "Stanza → NeMo-UK (h2e) → LilStressor v17 → UkrPhonemizer",
        "tn_id": "nemo_uk",
        "tn_opts": {
            "runtime_config": {
                "mode": "hybrid_spacy_pll",
                "device": "cpu",
                "optimization_profile": "h2e",
                "cache_dir": str(REPO_ROOT / "Research/Methods/Own/nemo-uk/.cache/regression"),
                "semantic_head_path": str(REPO_ROOT / "Research/Methods/Own/nemo-uk/.cache/semantic-head-v2.json"),
            }
        },
        "st_id": "lilstressor_uk",
        "g2p_id": "ukrainian_phonemizer",
        "has_child_worker": True,
    },
    "lilnorm_lil_espeak": {
        "label": "Stanza → LilNormalizer v10 → LilStressor v17 → eSpeak-UK",
        "tn_id": "lilnormalizer_uk",
        "tn_opts": {"threads": 1},
        "st_id": "lilstressor_uk",
        "g2p_id": "phonemizer_espeak_uk",
        "has_child_worker": False,
    },
    "cascade_dict_ukr": {
        "label": "Stanza → CustomCascade → UkrWordStress → UkrPhonemizer",
        "tn_id": "custom_cascade",
        "tn_opts": {"diagnostics_level": "basic"},
        "st_id": "ukrainian_word_stress",
        "g2p_id": "ukrainian_phonemizer",
        "has_child_worker": False,
    },
}

INTEGRATION_SCENARIOS = [
    {
        "id": "literary_measure",
        "text": "Вона купила 2 книжки і 5 кг яблук. Ціна замовлення — 145 грн.",
        "annotations": [],
    },
    {
        "id": "protected_code",
        "text": "На кабелі видно напис 42, а кількість становить 5 шт.",
        "annotations": [{"start": 22, "end": 24, "kind": "protected"}],
    },
]


class _ContextOnlyDetector:
    method = "caller-context"

    def rank(self, texts: list[str]) -> list[list[tuple[str, float]]]:
        return [[] for _ in texts]


class _TimedStage:
    """Thin wrapper recording wall-clock time of one Pipeline stage without modifying src/."""

    def __init__(self, name: str, inner: Any, bucket: dict[str, float]) -> None:
        self.name = name
        self._inner = inner
        self._bucket = bucket

    def process(self, document: Any) -> Any:
        t0 = time.perf_counter()
        try:
            return self._inner.process(document)
        finally:
            self._bucket[self.name] = (time.perf_counter() - t0) * 1000.0


def _render_phonemization(g2p_meta: dict[str, Any] | None) -> tuple[str, dict[str, int]]:
    """Extract actual phonetic transcription string and unit-type counts from metadata."""
    if not g2p_meta:
        return "", {}
    units = g2p_meta.get("units") or []
    parts = [str(u.get("value", "")) for u in units if isinstance(u, dict)]
    type_counts = Counter(str(u.get("unit_type", "UNKNOWN")) for u in units if isinstance(u, dict))
    return "".join(parts), dict(type_counts)


def _worker_main(chain_id: str, limit: int, warmup_records: int, measured_passes: int, seed: int) -> dict[str, Any]:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

    for sub in (
        REPO_ROOT / "Research/Methods/External/ukrainian-word-stress",
        REPO_ROOT / "Research/Methods/External/ukrainian-tts-preprocessing",
        REPO_ROOT / "Research/Methods/External/lilstressor-uk",
        REPO_ROOT / "Research/Methods/External/phonemizer",
        REPO_ROOT / "Research/Methods/External/lilnormalizer-uk",
        REPO_ROOT / "Research/Methods/Own/uk-rule-based-tn",
        REPO_ROOT / "Research/Methods/Own/uk-custom-cascade-tn/src",
    ):
        if str(sub) not in sys.path:
            sys.path.insert(0, str(sub))

    spec = CHAIN_SPECS[chain_id]
    t_construct0 = time.perf_counter()

    from src.phonemizer import UkrainianPhonemizer
    from tts_frontend import Pipeline
    from tts_frontend.adapters.custom_cascade import CODE_REVISION as CC_REV, CustomCascadeAdapter
    from tts_frontend.adapters.lilnormalizer import CODE_REVISION as LIL_REV, LilNormalizerAdapter
    from tts_frontend.adapters.lilstressor import LilStressorAdapter
    from tts_frontend.adapters.nemo_uk import NemoUKAdapter
    from tts_frontend.adapters.phonemizer_espeak import PhonemizerEspeakAdapter
    from tts_frontend.adapters.rule_based import RuleBasedAdapter
    from tts_frontend.adapters.stanza import StanzaSentenceSegmenter
    from tts_frontend.adapters.ukrainian_phonemizer import UkrainianPhonemizerAdapter
    from tts_frontend.adapters.ukrainian_word_stress import UkrainianWordStressAdapter
    from tts_frontend.analysis import TextAnalyzer
    from tts_frontend.normalization import EngineRegistry, NormalizationConfig, TextNormalizationTool, TextNormalizer
    from tts_frontend.phonemization import G2PEngineRegistry, PhonemizationConfig, PhonemizationTool, Phonemizer
    from tts_frontend.preprocessing import InputPreprocessor
    from tts_frontend.stress import StressEngineRegistry, StressMarker, StressMarkingConfig, StressMarkingTool

    tn_reg = EngineRegistry()
    nemo_adapter = None
    if spec["tn_id"] == "rule_based":
        tn_reg.register(
            RuleBasedAdapter.engine_id,
            lambda: RuleBasedAdapter(source_revision="7991a515497782f7ddf88102d67c65a2287f1686"),
        )
    elif spec["tn_id"] == "lilnormalizer_uk":
        tn_reg.register(
            LilNormalizerAdapter.engine_id,
            lambda: LilNormalizerAdapter(
                REPO_ROOT / "Code/tts_frontend/.models/lilnormalizer-uk/onnx",
                source_revision=LIL_REV,
            ),
        )
    elif spec["tn_id"] == "custom_cascade":
        tn_reg.register(
            CustomCascadeAdapter.engine_id,
            lambda: CustomCascadeAdapter(source_revision=CC_REV),
        )
    elif spec["tn_id"] == "nemo_uk":
        nemo_py = REPO_ROOT / "Research/Methods/Own/nemo-uk/.venv/bin/python"
        nemo_adapter = NemoUKAdapter(nemo_py)
        tn_reg.register(NemoUKAdapter.engine_id, lambda: nemo_adapter)

    st_reg = StressEngineRegistry()
    if spec["st_id"] == "ukrainian_word_stress":
        st_reg.register(UkrainianWordStressAdapter.engine_id, UkrainianWordStressAdapter)
    else:
        st_reg.register(
            LilStressorAdapter.engine_id,
            lambda: LilStressorAdapter(REPO_ROOT / "Code/tts_frontend/.models/lilstressor-uk", threads=1),
        )

    g2p_reg = G2PEngineRegistry()
    if spec["g2p_id"] == "ukrainian_phonemizer":
        g2p_reg.register(
            UkrainianPhonemizerAdapter.engine_id,
            lambda: UkrainianPhonemizerAdapter(
                UkrainianPhonemizer.phonemize,
                revision="f090a78a2a03fe94840013baafd6073a25dffa47",
            ),
        )
    else:
        g2p_reg.register(PhonemizerEspeakAdapter.engine_id, PhonemizerEspeakAdapter)

    stanza_seg = StanzaSentenceSegmenter(REPO_ROOT / "Code/tts_frontend/.models/stanza")
    stage_bucket: dict[str, float] = {}
    pipe = Pipeline.from_stages(
        preprocessing=_TimedStage("preprocessing", InputPreprocessor(), stage_bucket),
        analysis=_TimedStage("analysis", TextAnalyzer(segmenter=stanza_seg, detector=_ContextOnlyDetector()), stage_bucket),
        normalization=_TimedStage(
            "normalization",
            TextNormalizer(NormalizationConfig(engine=spec["tn_id"], engine_options=spec["tn_opts"]), tool=TextNormalizationTool(tn_reg)),
            stage_bucket,
        ),
        stress_marking=_TimedStage(
            "stress_marking",
            StressMarker(StressMarkingConfig(engine=spec["st_id"]), tool=StressMarkingTool(st_reg)),
            stage_bucket,
        ),
        phonemization=_TimedStage(
            "phonemization",
            Phonemizer(PhonemizationConfig(engine=spec["g2p_id"]), tool=PhonemizationTool(g2p_reg)),
            stage_bucket,
        ),
    )
    construct_ms = (time.perf_counter() - t_construct0) * 1000.0

    # Load Core TEST text-only inputs in fixed deterministic order.
    inps_path = REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset/standard-core/test/text-only/inputs.jsonl"
    all_rows = load_jsonl(inps_path)
    rng = random.Random(seed)
    order = list(range(len(all_rows)))
    rng.shuffle(order)
    selected = [all_rows[i] for i in order[:limit]] if limit < len(all_rows) else all_rows

    nemo_adapter_closed = False
    try:
        # First cold call includes lazy model/worker/FAR loading across all stages.
        stage_bucket.clear()
        t_cold0 = time.perf_counter()
        pipe.process(selected[0]["text"], language="uk")
        cold_first_call_ms = (time.perf_counter() - t_cold0) * 1000.0
        cold_stage_ms = {k: round(stage_bucket.get(k, 0.0), 3) for k in STAGE_NAMES}

        # Warmup: force lazy semantic/MLM/spaCy paths (for hybrid NeMo-UK) plus warmup slice.
        warmup_texts = [
            "Підрядник домовився з 300 постачальниками.",
            "Вона купила 2 книжки і 5 кг яблук. Ціна замовлення — 145 грн.",
        ] + [row["text"] for row in selected[: min(warmup_records, len(selected))]]
        for wtxt in warmup_texts:
            stage_bucket.clear()
            try:
                pipe.process(wtxt, language="uk")
            except Exception:  # noqa: BLE001 - prototype may fail on edge records
                pass

        # Measured passes.
        total_ms: list[float] = []
        stage_ms: dict[str, list[float]] = {k: [] for k in STAGE_NAMES}
        norm_statuses = Counter()
        stress_statuses = Counter()
        g2p_statuses = Counter()
        error_types = Counter()
        errors = 0
        total_chars = 0
        t_batch0 = time.perf_counter()

        for _ in range(measured_passes):
            for row in selected:
                txt = row["text"]
                total_chars += len(txt)
                stage_bucket.clear()
                t0 = time.perf_counter()
                try:
                    doc = pipe.process(txt, language="uk")
                    elapsed = (time.perf_counter() - t0) * 1000.0
                    total_ms.append(elapsed)
                    for k in STAGE_NAMES:
                        stage_ms[k].append(stage_bucket.get(k, 0.0))
                    norm_statuses[(doc.metadata.get("text_normalization") or {}).get("status", "missing")] += 1
                    stress_statuses[(doc.metadata.get("stress_marking") or {}).get("status", "missing")] += 1
                    g2p_statuses[(doc.metadata.get("phonemization") or {}).get("status", "missing")] += 1
                except Exception as exc:  # noqa: BLE001
                    elapsed = (time.perf_counter() - t0) * 1000.0
                    total_ms.append(elapsed)
                    for k in STAGE_NAMES:
                        stage_ms[k].append(stage_bucket.get(k, 0.0))
                    errors += 1
                    code = getattr(exc, "code", None)
                    error_types[f"{type(exc).__name__} ({code})" if code else type(exc).__name__] += 1

        wall_s = time.perf_counter() - t_batch0
        n_obs = len(selected) * measured_passes

        # Scenario traces with REAL IPA extracted from doc.metadata["phonemization"]["units"].
        traces = []
        for sc in INTEGRATION_SCENARIOS:
            stage_bucket.clear()
            t0 = time.perf_counter()
            try:
                doc = pipe.process(sc["text"], language="uk", annotations=sc["annotations"] or None)
                ms = (time.perf_counter() - t0) * 1000.0
                norm_m = doc.metadata.get("text_normalization") or {}
                str_m = doc.metadata.get("stress_marking") or {}
                g2p_m = doc.metadata.get("phonemization") or {}
                rendered_g2p, unit_types = _render_phonemization(g2p_m)
                traces.append(
                    {
                        "scenario": sc["id"],
                        "input": sc["text"],
                        "normalized": norm_m.get("normalized_text"),
                        "norm_status": norm_m.get("status"),
                        "stressed": str_m.get("stressed_text"),
                        "stress_status": str_m.get("status"),
                        "g2p_rendered": rendered_g2p,
                        "g2p_unit_types": unit_types,
                        "g2p_unit_count": len(g2p_m.get("units") or []),
                        "g2p_status": g2p_m.get("status"),
                        "g2p_warnings": [w.get("code") if isinstance(w, dict) else str(w) for w in (g2p_m.get("warnings") or [])],
                        "elapsed_ms": round(ms, 3),
                        "stage_ms": {k: round(stage_bucket.get(k, 0.0), 3) for k in STAGE_NAMES},
                        "error": None,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                ms = (time.perf_counter() - t0) * 1000.0
                traces.append(
                    {
                        "scenario": sc["id"],
                        "input": sc["text"],
                        "normalized": None,
                        "norm_status": "rejected",
                        "stressed": None,
                        "stress_status": None,
                        "g2p_rendered": None,
                        "g2p_unit_types": {},
                        "g2p_unit_count": 0,
                        "g2p_status": None,
                        "g2p_warnings": [],
                        "elapsed_ms": round(ms, 3),
                        "stage_ms": {k: round(stage_bucket.get(k, 0.0), 3) for k in STAGE_NAMES},
                        "error": f"{type(exc).__name__} ({getattr(exc, 'code', 'N/A')}): {exc}",
                    }
                )

        # Close child worker BEFORE reading RUSAGE_CHILDREN so macOS reports its peak RSS.
        rss_main_mib = rss_to_mib(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if nemo_adapter is not None:
            nemo_adapter.close()
            nemo_adapter_closed = True
        rss_child_mib = rss_to_mib(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss) if spec["has_child_worker"] else 0.0

        tot_sum = latency_summary(total_ms)
        mean_tot = tot_sum["mean_ms"] or 1e-9
        stage_summary = {}
        for k in STAGE_NAMES:
            s = latency_summary(stage_ms[k])
            s["share_of_mean_pct"] = (s["mean_ms"] / mean_tot) * 100.0
            stage_summary[k] = s

        return {
            "chain_id": chain_id,
            "label": spec["label"],
            "has_child_worker": spec["has_child_worker"],
            "records_per_pass": len(selected),
            "warmup_records": len(warmup_texts),
            "measured_passes": measured_passes,
            "total_observations": n_obs,
            "total_input_chars": total_chars,
            "avg_chars_per_record": total_chars / n_obs if n_obs else 0.0,
            "construct_ms": round(construct_ms, 3),
            "cold_first_call_ms": round(cold_first_call_ms, 3),
            "cold_total_startup_ms": round(construct_ms + cold_first_call_ms, 3),
            "cold_stage_ms": cold_stage_ms,
            "warm_wall_seconds": round(wall_s, 3),
            "warm_throughput_rec_per_s": n_obs / wall_s if wall_s > 0 else 0.0,
            "warm_throughput_char_per_s": total_chars / wall_s if wall_s > 0 else 0.0,
            "warm_total_latency": tot_sum,
            "warm_stages": stage_summary,
            "norm_statuses": dict(norm_statuses),
            "stress_statuses": dict(stress_statuses),
            "g2p_statuses": dict(g2p_statuses),
            "errors": errors,
            "error_types": dict(error_types),
            "peak_rss_main_mib": rss_main_mib,
            "peak_rss_child_mib": rss_child_mib,
            "traces": traces,
        }
    finally:
        if nemo_adapter is not None and not nemo_adapter_closed:
            nemo_adapter.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark full TTS Frontend Pipeline end-to-end speed.")
    parser.add_argument("--chains", nargs="*", default=list(CHAIN_SPECS.keys()))
    parser.add_argument("--limit", type=int, default=1100)
    parser.add_argument("--warmup-records", type=int, default=20)
    parser.add_argument("--measured-passes", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=str, default=None)
    # Internal flag to execute one chain in an isolated subprocess.
    parser.add_argument("--_worker", type=str, default=None)
    parser.add_argument("--_worker-out", type=str, default=None)
    args = parser.parse_args()

    if args._worker:
        res = _worker_main(args._worker, args.limit, args.warmup_records, args.measured_passes, args.seed)
        Path(args._worker_out).write_text(json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return

    out_dir = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "Research/Experiments/runs/exp06_pipeline_benchmark")
    out_dir.mkdir(parents=True, exist_ok=True)

    chain_results = []
    for cid in args.chains:
        if cid not in CHAIN_SPECS:
            raise SystemExit(f"Unknown chain id: {cid}")
        tmp_json = out_dir / f"{cid}.json"
        cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--_worker", cid,
            "--_worker-out", str(tmp_json),
            "--limit", str(args.limit),
            "--warmup-records", str(args.warmup_records),
            "--measured-passes", str(args.measured_passes),
            "--seed", str(args.seed),
        ]
        print(f"Benchmarking {cid} (limit={args.limit}, warmup={args.warmup_records}, passes={args.measured_passes})...", flush=True)
        subprocess.run(cmd, check=True)
        data = json.loads(tmp_json.read_text(encoding="utf-8"))
        chain_results.append(data)
        lt = data["warm_total_latency"]
        print(
            f"  cold_startup={data['cold_total_startup_ms']:.0f}ms | "
            f"warm mean={lt['mean_ms']:.2f}ms med={lt['median_ms']:.2f}ms p95={lt['p95_ms']:.2f}ms | "
            f"Q={data['warm_throughput_rec_per_s']:.1f} rec/s ({data['warm_throughput_char_per_s']:.0f} ch/s) | "
            f"RSS main={data['peak_rss_main_mib']:.1f} child={data['peak_rss_child_mib']:.1f} MiB",
            flush=True,
        )

    report = {
        "benchmark": "TTS Frontend Pipeline end-to-end benchmark",
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "dataset": "UK-TN-Spelling-Dataset Core TEST text-only (4dcd6552)",
        "records_per_pass": args.limit,
        "warmup_records": args.warmup_records,
        "measured_passes": args.measured_passes,
        "seed": args.seed,
        "threads": 1,
        "device": "cpu",
        "lid_detector": "caller-context (_ContextOnlyDetector; isolates Stanza segmentation)",
        "chains": chain_results,
    }
    report_path = out_dir / "report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Saved {report_path}", flush=True)


if __name__ == "__main__":
    main()
