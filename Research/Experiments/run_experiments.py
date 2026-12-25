"""Orchestrator for reproducible EXP-02, EXP-03, and EXP-04 runs.

Reads the locked pre-TEST manifest (pre_test_protocol_v1.json), verifies dataset
SHA-256 sums and ordered ID digests, runs each configured engine in a fresh
isolated child process (via engine_worker.py), and calls evaluate.py post-hoc.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

EXPERIMENTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXPERIMENTS_DIR.parents[1]
sys.path.insert(0, str(EXPERIMENTS_DIR))

from evaluate import evaluate_run_dir  # noqa: E402
from metrics import load_jsonl, load_protocol, sha256_file, sha256_text, verify_sha256sums, write_jsonl  # noqa: E402

CONFIG_SPECS: dict[str, dict[str, Any]] = {
    "identity": {
        "config_id": "identity",
        "engine_type": "identity",
        "suite": ["exp02", "exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "rule_based": {
        "config_id": "rule_based",
        "engine_type": "rule_based",
        "expected_revision": "7991a515497782f7ddf88102d67c65a2287f1686",
        "engine_options": {
            "locale": "uk-UA",
            "punctuation_policy": "preserve_terminal",
            "latin_names": "en-GB",
        },
        "suite": ["exp02", "exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "nemo_uk_deterministic_routed": {
        "config_id": "nemo_uk_deterministic_routed",
        "engine_type": "nemo_uk",
        "runtime_config": {"mode": "deterministic_routed", "optimization_profile": "h1"},
        "suite": ["exp02", "exp03", "exp04"],
        "supports_locks": False,
        "python_group": "tts",
    },
    "nemo_uk_rules": {
        "config_id": "nemo_uk_rules",
        "engine_type": "nemo_uk",
        "runtime_config": {"mode": "rules", "optimization_profile": "h1"},
        "suite": ["exp02", "exp03", "exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "nemo_uk_hybrid_pll": {
        "config_id": "nemo_uk_hybrid_pll",
        "engine_type": "nemo_uk",
        "runtime_config": {
            "mode": "hybrid_pll",
            "morphology_policy": "none",
            "optimization_profile": "h1",
        },
        "suite": ["exp02", "exp03", "exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "nemo_uk_hybrid_spacy_pll_none": {
        "config_id": "nemo_uk_hybrid_spacy_pll_none",
        "engine_type": "nemo_uk",
        "runtime_config": {
            "mode": "hybrid_spacy_pll",
            "morphology_policy": "none",
            "optimization_profile": "h1",
        },
        "suite": ["exp03"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "nemo_uk_hybrid_spacy_pll": {
        "config_id": "nemo_uk_hybrid_spacy_pll",
        "engine_type": "nemo_uk",
        "runtime_config": {
            "mode": "hybrid_spacy_pll",
            "morphology_policy": "hard",
            "optimization_profile": "h1",
        },
        "suite": ["exp02", "exp03", "exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "nemo_uk_hybrid_spacy_pll_h2d": {
        "config_id": "nemo_uk_hybrid_spacy_pll_h2d",
        "engine_type": "nemo_uk",
        "runtime_config": {
            "mode": "hybrid_spacy_pll",
            "morphology_policy": "hard",
            "optimization_profile": "h2d",
        },
        "suite": ["exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "nemo_uk_hybrid_spacy_pll_h2e": {
        "config_id": "nemo_uk_hybrid_spacy_pll_h2e",
        "engine_type": "nemo_uk",
        "runtime_config": {
            "mode": "hybrid_spacy_pll",
            "morphology_policy": "hard",
            "optimization_profile": "h2e",
        },
        "suite": ["exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "lilnormalizer_uk_v10": {
        "config_id": "lilnormalizer_uk_v10",
        "engine_type": "lilnormalizer_uk",
        "suite": ["exp02", "exp04"],
        "supports_locks": True,
        "python_group": "tts",
    },
    "gemma_3_270m_uk_verbalizer": {
        "config_id": "gemma_3_270m_uk_verbalizer",
        "engine_type": "gemma_uk",
        "suite": ["exp02", "exp04"],
        "supports_locks": False,
        "python_group": "tts",
    },
}


def _select_configs(suite: str, explicit: list[str] | None) -> list[str]:
    if explicit:
        unknown = [c for c in explicit if c not in CONFIG_SPECS]
        if unknown:
            raise ValueError(f"Unknown config IDs: {unknown}. Valid: {sorted(CONFIG_SPECS)}")
        return explicit
    if suite == "all":
        return list(CONFIG_SPECS)
    return [cid for cid, spec in CONFIG_SPECS.items() if suite in spec["suite"]]


def _prepare_blind_inputs(dataset_root: Path, split: str, out_dir: Path, proto: dict) -> Path:
    sp = proto["dataset"]["splits"][split]
    if split in ("core_text_only", "core_metadata_aware"):
        src_path = dataset_root / sp["inputs_file"]
        expected_sha = sp["inputs_sha256"]
        got_sha = sha256_file(src_path)
        if got_sha != expected_sha:
            raise RuntimeError(f"Inputs SHA mismatch for {split}: {got_sha} != {expected_sha}")
        ids = [r["id"] for r in load_jsonl(src_path)]
        id_sha = sha256_text("\n".join(ids))
        if id_sha != sp["id_list_sha256"]:
            raise RuntimeError(f"ID list SHA mismatch for {split}: {id_sha} != {sp['id_list_sha256']}")
        return src_path

    if split == "extension_test":
        src_path = dataset_root / sp["records_file"]
        got_sha = sha256_file(src_path)
        if got_sha != sp["records_sha256"]:
            raise RuntimeError(f"Extension records SHA mismatch: {got_sha} != {sp['records_sha256']}")
        recs = load_jsonl(src_path)
        ids = [r["id"] for r in recs]
        id_sha = sha256_text("\n".join(ids))
        if id_sha != sp["id_list_sha256"]:
            raise RuntimeError(f"ID list SHA mismatch for {split}: {id_sha} != {sp['id_list_sha256']}")
        # Materialize strictly blind inputs JSONL (id + text only; no spans/targets).
        blind_path = out_dir / "blind_extension_inputs.jsonl"
        write_jsonl(blind_path, [{"id": r["id"], "text": r["text"]} for r in recs])
        return blind_path

    raise ValueError(f"Unsupported split: {split}")


def _run_worker(
    python_exe: str,
    spec: dict[str, Any],
    inputs_path: Path,
    cfg_out_dir: Path,
    *,
    action: str,
    args: argparse.Namespace,
    warmup: int,
    measured: int,
    order_file: Path | None,
) -> subprocess.CompletedProcess:
    cmd = [
        python_exe,
        "-B",
        str(EXPERIMENTS_DIR / "engine_worker.py"),
        "--config-json",
        json.dumps(spec),
        "--inputs",
        str(inputs_path),
        "--output-dir",
        str(cfg_out_dir),
        "--action",
        action,
        "--methods",
        str(args.methods),
        "--model-cache",
        str(args.model_cache),
        "--device",
        args.device,
        "--threads",
        str(args.threads),
        "--warmup-passes",
        str(warmup),
        "--measured-passes",
        str(measured),
    ]
    if args.nemo_python:
        cmd += ["--nemo-python", str(args.nemo_python)]
    if args.nemo_cache:
        cmd += ["--nemo-cache", str(args.nemo_cache)]
    if args.semantic_head:
        cmd += ["--semantic-head", str(args.semantic_head)]
    if order_file is not None:
        cmd += ["--input-order-json", str(order_file)]
    if args.limit is not None:
        cmd += ["--limit", str(args.limit)]

    env = dict(os.environ)
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env.setdefault("OMP_NUM_THREADS", str(args.threads))
    env.setdefault("OPENBLAS_NUM_THREADS", str(args.threads))
    env.setdefault("MKL_NUM_THREADS", str(args.threads))
    return subprocess.run(cmd, env=env, text=True, capture_output=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("exp02", "exp03", "exp04", "all"), default="exp02")
    parser.add_argument(
        "--split",
        choices=("core_text_only", "core_metadata_aware", "extension_test"),
        default="core_text_only",
    )
    parser.add_argument("--configs", nargs="+", help="Explicit config IDs to run")
    parser.add_argument("--mode", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--limit", type=int, help="Override record limit (smoke mode defaults to 10)")
    parser.add_argument("--init-runs", type=int, help="Override init_runs count (defaults to locked protocol in full mode)")
    parser.add_argument("--warmup-passes", type=int, help="Override warmup_passes count (defaults to locked protocol in full mode)")
    parser.add_argument("--measured-passes", type=int, help="Override measured_passes count (defaults to locked protocol in full mode)")
    default_tts_py = os.environ.get("TTS_PY")
    if not default_tts_py:
        cand = REPO_ROOT / "Code/tts_frontend/.venv/bin/python"
        default_tts_py = str(cand) if cand.exists() else sys.executable
    default_nemo_py = os.environ.get("TTS_FRONTEND_NEMO_PYTHON") or os.environ.get("NEMO_PY")
    if not default_nemo_py:
        cand = REPO_ROOT / "Research/Methods/Own/nemo-uk/.venv/bin/python"
        default_nemo_py = str(cand) if cand.exists() else None
    default_nemo_cache = os.environ.get("TTS_FRONTEND_NEMO_CACHE_DIR") or os.environ.get("NEMO_CACHE")
    if not default_nemo_cache:
        cand = REPO_ROOT / "Research/Methods/Own/nemo-uk/.cache/regression"
        default_nemo_cache = str(cand) if cand.exists() else None
    default_sem_head = os.environ.get("TTS_FRONTEND_NEMO_SEMANTIC_HEAD") or str(
        REPO_ROOT / "Research/Methods/Own/nemo-uk/models/semantic-head-v2.json"
    )
    default_methods = os.environ.get("TTS_FRONTEND_METHODS_ROOT") or str(REPO_ROOT / "Research/Methods")
    default_model_cache = os.environ.get("TTS_FRONTEND_MODEL_CACHE") or str(REPO_ROOT / "Code/tts_frontend/.models")

    parser.add_argument("--tts-python", default=default_tts_py, help="Python 3.13 executable for tts_frontend & adapters")
    parser.add_argument("--nemo-python", type=Path, default=Path(default_nemo_py) if default_nemo_py else None, help="Python 3.11 executable for NeMo-UK worker")
    parser.add_argument("--nemo-cache", type=Path, default=Path(default_nemo_cache) if default_nemo_cache else None, help="Writable NeMo-UK FAR cache directory")
    parser.add_argument("--semantic-head", type=Path, default=Path(default_sem_head), help="Path to semantic-head-v2.json")
    parser.add_argument("--methods", type=Path, default=Path(default_methods))
    parser.add_argument("--model-cache", type=Path, default=Path(default_model_cache))
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument(
        "--protocol",
        type=Path,
        default=REPO_ROOT / "Research/Data/Specifications/pre_test_protocol_v1.json",
    )
    args = parser.parse_args()

    proto = load_protocol(args.protocol)
    ds_root = REPO_ROOT / proto["dataset"]["repository"]
    ok_sums, failures = verify_sha256sums(ds_root)
    if failures:
        raise RuntimeError(f"Dataset SHA256SUMS verification failed: {failures}")
    print(f"Verified dataset SHA256SUMS: {ok_sums}/32 OK")

    selected = _select_configs(args.suite, args.configs)
    if args.split == "core_metadata_aware":
        skipped = [c for c in selected if not CONFIG_SPECS[c]["supports_locks"]]
        if skipped:
            print(f"Skipping configs without caller-lock support on {args.split}: {skipped}")
        selected = [c for c in selected if CONFIG_SPECS[c]["supports_locks"]]

    exec_cfg = proto["execution_protocol"]
    if args.mode == "full":
        init_runs = args.init_runs if args.init_runs is not None else exec_cfg["init_runs"]
        warmup = args.warmup_passes if args.warmup_passes is not None else exec_cfg["warmup_passes"]
        measured = args.measured_passes if args.measured_passes is not None else exec_cfg["measured_passes"]
        seed = exec_cfg["input_order_seed"]
        bootstrap_resamples = proto["statistics"]["bootstrap"]["resamples"]
    else:
        if args.limit is None:
            args.limit = 10
        init_runs = args.init_runs if args.init_runs is not None else 1
        warmup = args.warmup_passes if args.warmup_passes is not None else 0
        measured = args.measured_passes if args.measured_passes is not None else 1
        seed = exec_cfg["input_order_seed"]
        bootstrap_resamples = 200

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = args.out_dir or (EXPERIMENTS_DIR / "runs" / f"{args.suite}_{args.split}_{args.mode}_{stamp}")
    run_dir.mkdir(parents=True, exist_ok=True)

    inputs_path = _prepare_blind_inputs(ds_root, args.split, run_dir, proto)
    n_inputs = len(load_jsonl(inputs_path))
    eff_n = min(n_inputs, args.limit) if args.limit is not None else n_inputs
    order = list(range(eff_n))
    random.Random(seed).shuffle(order)
    order_file = run_dir / "input_order.json"
    order_file.write_text(json.dumps(order) + "\n", encoding="utf-8")

    # Interleaved block order across configurations recorded in run manifest.
    block_order = list(selected)
    random.Random(seed).shuffle(block_order)
    manifest = {
        "protocol_id": proto["protocol_id"],
        "suite": args.suite,
        "split": args.split,
        "mode": args.mode,
        "limit": args.limit,
        "configs": selected,
        "interleaved_block_order": block_order,
        "init_runs": init_runs,
        "warmup_passes": warmup,
        "measured_passes": measured,
        "seed": seed,
        "inputs_file": str(inputs_path),
        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "results": {},
    }

    for cid in block_order:
        spec = CONFIG_SPECS[cid]
        cfg_dir = run_dir / cid
        cfg_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== Running {cid} (init_runs={init_runs}, warmup={warmup}, measured={measured}) ===")
        if args.mode == "full" and init_runs > 1:
            for r_i in range(init_runs):
                init_dir = cfg_dir / "inits" / f"init_{r_i}"
                proc_i = _run_worker(
                    args.tts_python, spec, inputs_path, init_dir,
                    action="init_only", args=args, warmup=0, measured=0, order_file=None,
                )
                if proc_i.returncode != 0:
                    print(f"  [init_{r_i} FAILED] {proc_i.stderr.strip()[:400]}")
                    manifest["results"][cid] = {"status": "init_failed", "stderr": proc_i.stderr.strip()[-1000:]}
                    break
        if cid in manifest["results"]:
            continue

        proc = _run_worker(
            args.tts_python, spec, inputs_path, cfg_dir,
            action="run", args=args, warmup=warmup, measured=measured, order_file=order_file,
        )
        if proc.returncode != 0:
            print(f"  [FAILED] {proc.stderr.strip()[:400]}")
            manifest["results"][cid] = {"status": "failed", "stderr": proc.stderr.strip()[-1000:]}
        else:
            print(f"  [OK] -> {cfg_dir / 'predictions.jsonl'}")
            manifest["results"][cid] = {"status": "ok"}

    manifest["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    (run_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )

    if any(v["status"] == "ok" for v in manifest["results"].values()):
        print("\nEvaluating completed configurations post-hoc...")
        evaluate_run_dir(
            run_dir, args.split, args.protocol, resamples_override=bootstrap_resamples
        )
        print(f"Report written: {run_dir / 'report.md'}")
    else:
        print("\nNo configurations succeeded; skipped evaluation.")


if __name__ == "__main__":
    main()
