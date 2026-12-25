"""Isolated single-engine worker for reproducible EXP-02/03/04 runs.

Always runs one engine configuration inside its own fresh process so cold
initialization time and Peak RSS are never polluted by other engines.

Uses tts_frontend adapters when available in the active Python environment.
Supports pure-stdlib fallback for `identity` and direct `rule_based` core
normalizer (text-only only; explicitly refuses caller locks without the adapter).
"""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import os
import platform
import resource
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

EXPERIMENTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXPERIMENTS_DIR.parents[1]
sys.path.insert(0, str(EXPERIMENTS_DIR))

from metrics import load_jsonl, rss_to_mib, sha256_file, sha256_json, sha256_text, write_jsonl  # noqa: E402


def _read_git_head(path: Path) -> tuple[str | None, str]:
    """Read HEAD commit via git CLI (checking Homebrew too), falling back to .git metadata."""
    for git_bin in ("git", "/opt/homebrew/bin/git", "/usr/local/bin/git"):
        try:
            sha = subprocess.check_output(
                [git_bin, "-C", str(path), "rev-parse", "HEAD"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            if sha:
                return sha, "git_cli"
        except (OSError, subprocess.CalledProcessError):
            continue

    dot_git = path / ".git"
    try:
        if dot_git.is_file():
            content = dot_git.read_text(encoding="utf-8").strip()
            if content.startswith("gitdir:"):
                git_dir = (path / content.split(":", 1)[1].strip()).resolve()
            else:
                return None, "unavailable"
        elif dot_git.is_dir():
            git_dir = dot_git
        else:
            return None, "unavailable"
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref:"):
            ref = head.split(":", 1)[1].strip()
            ref_file = git_dir / ref
            if ref_file.is_file():
                return ref_file.read_text(encoding="utf-8").strip(), "git_meta"
            packed = git_dir / "packed-refs"
            if packed.is_file():
                for line in packed.read_text(encoding="utf-8").splitlines():
                    if line and not line.startswith(("#", "^")):
                        parts = line.split()
                        if len(parts) == 2 and parts[1] == ref:
                            return parts[0], "git_meta"
        elif len(head) == 40:
            return head, "git_meta"
    except OSError:
        pass
    return None, "unavailable"


def _pkg_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _env_passport(threads: int, device: str) -> dict[str, Any]:
    pkgs = [
        "regex",
        "numpy",
        "onnxruntime",
        "llama-cpp-python",
        "torch",
        "transformers",
        "spacy",
        "pynini",
        "nemo-text-processing",
        "tts-frontend-toolkit",
        "uk-rule-based-tn",
        "uk-tn-runtime",
    ]
    return {
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count(),
        "threads_requested": threads,
        "device_requested": device,
        "offline_env": {
            "HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE"),
            "TRANSFORMERS_OFFLINE": os.environ.get("TRANSFORMERS_OFFLINE"),
        },
        "thread_env": {
            k: os.environ.get(k)
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
        },
        "packages": {p: _pkg_version(p) for p in pkgs if _pkg_version(p) is not None},
    }


def _verify_checkout(path: Path, expected_sha: str | None) -> tuple[str | None, str]:
    rev, src = _read_git_head(path)
    if expected_sha and rev and rev != expected_sha:
        raise RuntimeError(f"Revision mismatch in {path}: got {rev}, expected {expected_sha}")
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    return rev, src


def _extract_spans(engine_key: str, result_obj: Any) -> list[dict]:
    """Extract normalized span records from a tts_frontend NormalizationResult or rule_based Result."""
    raw_spans = getattr(result_obj, "spans", None)
    if raw_spans is None and isinstance(getattr(result_obj, "diagnostics", None), dict):
        raw_spans = result_obj.diagnostics.get("spans")
    out: list[dict] = []
    for sp in raw_spans or []:
        if isinstance(sp, dict):
            d = dict(sp)
        elif hasattr(sp, "__dataclass_fields__"):
            d = asdict(sp)
        else:
            continue
        start, end = d.get("start"), d.get("end")
        if type(start) is not int or type(end) is not int:
            continue
        cls = d.get("semiotic_class") or d.get("class")
        if not cls and d.get("rule_id"):
            cls = str(d["rule_id"]).split(".")[0]
        out.append(
            {
                "start": start,
                "end": end,
                "original": d.get("original") or d.get("raw"),
                "replacement": d.get("replacement") if d.get("replacement") is not None else d.get("norm"),
                "class": cls,
                "status": d.get("status"),
                "rule_id": d.get("rule_id"),
                "reason": d.get("reason"),
            }
        )
    return out


def _format_locks(locks: list[dict]) -> list[dict] | None:
    if not locks:
        return None
    return [
        {"start": int(x["start"]), "end": int(x["end"]), "kind": "protected"}
        for x in locks
    ]


def _pack_result(engine_key: str, res: Any) -> dict[str, Any]:
    out_text = res.normalized_text
    if out_text is None:
        warn_codes = [w.code for w in (res.warnings or [])]
        raise RuntimeError(f"{engine_key} returned status={res.status} without normalized_text (warnings={warn_codes})")
    return {
        "text": out_text,
        "status": res.status,
        "warnings": [w.code for w in (res.warnings or [])],
        "spans": _extract_spans(engine_key, res),
        "diagnostics": res.diagnostics,
        "metadata": res.metadata,
    }


def _build_engine(spec: dict[str, Any], args: argparse.Namespace):
    """Instantiate the configured engine and return (callable_fn, close_fn, meta)."""
    engine_type = spec["engine_type"]
    methods = args.methods.resolve()
    model_cache = args.model_cache.resolve()

    if engine_type == "identity":
        return (
            lambda text, locks: {
                "text": text,
                "status": "success",
                "warnings": [],
                "spans": [],
                "diagnostics": None,
                "metadata": {"adapter": "identity_verbatim"},
            },
            lambda: None,
            {"adapter": "identity_verbatim", "source_revision": None, "revision_source": "builtin"},
        )

    # Check if tts_frontend is available for adapter-contract execution.
    has_tts_frontend = False
    try:
        importlib.import_module("tts_frontend")
        has_tts_frontend = True
    except ImportError:
        pass

    if engine_type == "rule_based":
        rb_path = methods / "Own/uk-rule-based-tn"
        rev, rev_src = _verify_checkout(rb_path, spec.get("expected_revision"))
        if has_tts_frontend:
            from tts_frontend.adapters.rule_based import RuleBasedAdapter
            from tts_frontend.normalization.config import NormalizationConfig
            from tts_frontend.normalization.contracts import NormalizationInput

            adapter = RuleBasedAdapter(source_revision=rev)
            cfg = NormalizationConfig(
                engine="rule_based",
                engine_options=spec.get("engine_options", {}),
            )

            def run_rb(text: str, locks: list[dict]):
                inp = NormalizationInput(
                    text=text,
                    context_language="uk",
                    protected_ranges=_format_locks(locks),
                )
                return _pack_result("rule_based", adapter.normalize(inp, cfg))

            return run_rb, lambda: None, {
                "adapter": "tts_frontend.RuleBasedAdapter",
                "source_revision": rev,
                "revision_source": rev_src,
            }

        # Pure-stdlib fallback for text-only baseline execution without regex/tts_frontend.
        import rule_based as rb_mod

        if not Path(rb_mod.__file__).resolve().is_relative_to(rb_path):
            raise RuntimeError("rule_based imported from unexpected checkout")
        opts = {
            "locale": "uk-UA",
            "punctuation_policy": "preserve_terminal",
            "latin_names": "en-GB",
            **spec.get("engine_options", {}),
        }
        core = rb_mod.core_normalizer(**opts)

        def run_rb_direct(text: str, locks: list[dict]):
            if locks:
                raise RuntimeError(
                    "LOCK_UNSUPPORTED_WITHOUT_ADAPTER: rule_based direct fallback does not enforce caller locks; install tts_frontend."
                )
            res = core.normalize(text)
            traces = [asdict(t) for t in res.trace]
            has_unresolved = any(t.get("status") == "unresolved" for t in traces)
            return {
                "text": res.text,
                "status": "partial" if has_unresolved else "success",
                "warnings": ["RULE_BASED_UNRESOLVED"] if has_unresolved else [],
                "spans": [
                    {
                        "start": t["start"],
                        "end": t["end"],
                        "original": t.get("original"),
                        "replacement": t.get("replacement"),
                        "class": (t.get("rule_id") or "").split(".")[0] or None,
                        "status": t.get("status"),
                        "rule_id": t.get("rule_id"),
                        "reason": t.get("reason"),
                    }
                    for t in traces
                ],
                "diagnostics": {"options": opts, "trace_count": len(traces)},
                "metadata": {"adapter": "direct_core_normalizer", "source_revision": rev},
            }

        return run_rb_direct, lambda: None, {
            "adapter": "direct_core_normalizer",
            "source_revision": rev,
            "revision_source": rev_src,
            "options": opts,
        }

    if not has_tts_frontend:
        raise RuntimeError(
            f"Engine '{engine_type}' requires tts_frontend installed in {sys.executable}. "
            "Pass --tts-python pointing to your prepared Code/tts_frontend Python 3.13 environment."
        )

    from tts_frontend.normalization.config import NormalizationConfig
    from tts_frontend.normalization.contracts import NormalizationInput

    if engine_type == "nemo_uk":
        if not args.nemo_python:
            raise RuntimeError("nemo_uk requires --nemo-python pointing to the prepared NeMo-UK Python 3.11 interpreter.")
        from tts_frontend.adapters.nemo_uk import NemoUKAdapter

        nemo_path = methods / "Own/nemo-uk"
        rev, rev_src = _read_git_head(nemo_path)
        rt_cfg = dict(spec.get("runtime_config", {}))
        rt_cfg["device"] = args.device
        rt_cfg["local_files_only"] = True
        if args.nemo_cache:
            rt_cfg["cache_dir"] = str(Path(args.nemo_cache).expanduser().resolve())
        if rt_cfg.get("mode", "").startswith("hybrid_"):
            sem_head = args.semantic_head or (nemo_path / "models/semantic-head-v2.json")
            rt_cfg["semantic_head_path"] = str(Path(sem_head).expanduser().resolve())
        # Initialize worker eagerly inside init timer by sending a tiny no-op probe later? No,
        # initialize via normalize on empty warmup or force _Worker inside init if requested.
        adapter = NemoUKAdapter(args.nemo_python)
        cfg = NormalizationConfig(
            engine="nemo_uk",
            engine_options={"runtime_config": rt_cfg, "timeout_seconds": spec.get("timeout_seconds", 120)},
        )

        # Force eager worker startup inside cold-init measurement so init_seconds reflects real load.
        init_res = adapter.normalize(NormalizationInput(text="Привіт.", context_language="uk"), cfg)
        worker_runtime = (init_res.metadata or {}).get("runtime", {})

        def run_nemo(text: str, locks: list[dict]):
            inp = NormalizationInput(
                text=text,
                context_language="uk",
                protected_ranges=_format_locks(locks),
            )
            res = adapter.normalize(inp, cfg)
            packed = _pack_result("nemo_uk", res)
            packed["spans"] = []
            return packed

        return run_nemo, adapter.close, {
            "adapter": "tts_frontend.NemoUKAdapter",
            "source_revision": rev,
            "revision_source": rev_src,
            "runtime_config": rt_cfg,
            "worker_runtime": worker_runtime,
        }

    if engine_type == "lilnormalizer_uk":
        from tts_frontend.adapters.lilnormalizer import CODE_REVISION, LilNormalizerAdapter

        src_path = methods / "External/lilnormalizer-uk"
        rev, rev_src = _verify_checkout(src_path, CODE_REVISION)
        onnx_dir = model_cache / "lilnormalizer-uk/onnx"
        adapter = LilNormalizerAdapter(onnx_dir, source_revision=rev)
        provider = "CoreMLExecutionProvider" if args.device == "coreml" else "CPUExecutionProvider"
        cfg = NormalizationConfig(
            engine="lilnormalizer_uk",
            engine_options={"threads": args.threads, "provider": provider},
        )
        # Eagerly load ONNX sessions during init timer.
        init_res = adapter.normalize(NormalizationInput(text="Привіт.", context_language="uk"), cfg)

        def run_lil(text: str, locks: list[dict]):
            inp = NormalizationInput(
                text=text,
                context_language="uk",
                protected_ranges=_format_locks(locks),
            )
            return _pack_result("lilnormalizer_uk", adapter.normalize(inp, cfg))

        return run_lil, lambda: None, {
            "adapter": "tts_frontend.LilNormalizerAdapter",
            "source_revision": rev,
            "revision_source": rev_src,
            "model_dir": str(onnx_dir),
            "threads": args.threads,
            "provider": provider,
            "init_metadata": init_res.metadata,
        }

    if engine_type == "gemma_uk":
        from tts_frontend.adapters.gemma_uk import GemmaUKAdapter

        repo_path = methods / "External/gemma-3-270m-uk-verbalizer"
        gguf_path = model_cache / "gemma-3-270m-uk-verbalizer/gguf/model-f16.gguf"
        rev, rev_src = _read_git_head(repo_path)
        adapter = GemmaUKAdapter(repo_path, gguf_path)
        dev = "gpu" if args.device in ("gpu", "metal") else "cpu"
        cfg = NormalizationConfig(
            engine="gemma_uk",
            engine_options={"device": dev, "threads": args.threads, "max_new_tokens": 192},
        )
        # Eagerly load GGUF model (digit router would skip model load on pure digits).
        init_res = adapter.normalize(NormalizationInput(text="Привіт.", context_language="uk"), cfg)

        def run_gemma(text: str, locks: list[dict]):
            inp = NormalizationInput(
                text=text,
                context_language="uk",
                protected_ranges=_format_locks(locks),
            )
            res = adapter.normalize(inp, cfg)
            packed = _pack_result("gemma_uk", res)
            packed["spans"] = []
            return packed

        return run_gemma, lambda: None, {
            "adapter": "tts_frontend.GemmaUKAdapter",
            "source_revision": rev,
            "revision_source": rev_src,
            "model_path": str(gguf_path),
            "device": dev,
            "threads": args.threads,
            "max_new_tokens": 192,
            "init_metadata": init_res.metadata,
        }

    if engine_type == "custom_cascade":
        from tts_frontend.adapters.custom_cascade import CODE_REVISION, CustomCascadeAdapter

        src_path = methods / "Own/uk-custom-cascade-tn"
        rev, rev_src = _verify_checkout(src_path, CODE_REVISION)
        if str(src_path / "src") not in sys.path:
            sys.path.insert(0, str(src_path / "src"))
        adapter = CustomCascadeAdapter(source_revision=rev)
        cfg = NormalizationConfig(
            engine="custom_cascade",
            engine_options=spec.get("engine_options", {"diagnostics_level": "basic"}),
        )

        def run_cc(text: str, locks: list[dict]):
            inp = NormalizationInput(
                text=text,
                context_language="uk",
                protected_ranges=_format_locks(locks),
            )
            return _pack_result("custom_cascade", adapter.normalize(inp, cfg))

        return run_cc, lambda: None, {
            "adapter": "tts_frontend.CustomCascadeAdapter",
            "source_revision": rev,
            "revision_source": rev_src,
        }

    raise ValueError(f"Unsupported engine_type: {engine_type}")


def _decision_fingerprint(diag: Any) -> str | None:
    if not isinstance(diag, dict):
        return None
    keys = (
        "decisions",
        "protected_spans",
        "temporal_realizations",
        "quantity_realizations",
        "compound_compositions",
        "numeric_resolutions",
        "lexical_resolutions",
    )
    if not any(k in diag for k in keys):
        return None
    subset: dict[str, Any] = {}
    for k in keys:
        if k in diag:
            subset[k] = diag[k]
    if "trace" in diag and isinstance(diag["trace"], list):
        traces = []
        for tr in diag["trace"]:
            if isinstance(tr, dict):
                t = dict(tr)
                t.pop("pll_margin", None)
                if "scores" in t and isinstance(t["scores"], list):
                    t["scores"] = [x.get("text") if isinstance(x, dict) else x for x in t["scores"]]
                traces.append(t)
        subset["trace"] = traces
    return sha256_json(subset)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-json", required=True, help="JSON string describing engine configuration")
    parser.add_argument("--inputs", type=Path, required=True, help="Blind inputs JSONL file")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--action", choices=("init_only", "run"), default="run")
    parser.add_argument("--methods", type=Path, default=REPO_ROOT / "Research/Methods")
    parser.add_argument("--model-cache", type=Path, default=REPO_ROOT / "Code/tts_frontend/.models")
    parser.add_argument("--nemo-python", type=Path)
    parser.add_argument("--nemo-cache", type=Path)
    parser.add_argument("--semantic-head", type=Path)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--warmup-passes", type=int, default=0)
    parser.add_argument("--measured-passes", type=int, default=1)
    parser.add_argument("--input-order-json", type=Path, help="Optional JSON list of indices for fixed order")
    parser.add_argument("--limit", type=int, help="Optional limit for smoke runs")
    args = parser.parse_args()

    # Enforce offline execution inside worker.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

    spec = json.loads(args.config_json)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    init_t0 = time.perf_counter()
    run_fn, close_fn, engine_meta = _build_engine(spec, args)
    init_seconds = time.perf_counter() - init_t0
    init_rss_mib = rss_to_mib(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

    try:
        if args.action == "init_only":
            close_fn()
            init_children_rss_mib = rss_to_mib(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
            summary = {
                "config_id": spec["config_id"],
                "action": "init_only",
                "init_seconds": init_seconds,
                "init_peak_rss_mib": init_rss_mib,
                "init_children_peak_rss_mib": init_children_rss_mib if spec["engine_type"] == "nemo_uk" else None,
                "engine_meta": engine_meta,
                "env": _env_passport(args.threads, args.device),
            }
            (args.output_dir / "init_result.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
            )
            return

        rows = load_jsonl(args.inputs)
        if args.limit is not None:
            rows = rows[: args.limit]
        if args.input_order_json and args.input_order_json.is_file():
            order = json.loads(args.input_order_json.read_text(encoding="utf-8"))
            order = [i for i in order if i < len(rows)]
            rows = [rows[i] for i in order]

        # Warmup passes (not included in timing stats).
        for _ in range(args.warmup_passes):
            for r in rows:
                try:
                    run_fn(r["text"], r.get("locks") or [])
                except Exception:
                    pass

        pass_summaries = []
        final_predictions: list[dict] = []
        for p_idx in range(args.measured_passes):
            pass_rows: list[dict] = []
            pass_t0 = time.perf_counter()
            total_chars = 0
            failures = 0
            for r in rows:
                text = r["text"]
                locks = r.get("locks") or []
                total_chars += len(text)
                t0 = time.perf_counter()
                try:
                    res = run_fn(text, locks)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    out_text = res["text"]
                    rec = {
                        "id": r["id"],
                        "text": out_text,
                        "output_sha256": sha256_text(out_text),
                        "decision_sha256": _decision_fingerprint(res.get("diagnostics")),
                        "status": res["status"],
                        "warnings": res.get("warnings") or [],
                        "latency_ms": elapsed_ms,
                        "spans": res.get("spans") or [],
                        "error": None,
                    }
                    # Keep compact counters/metadata from diagnostics for EXP-03/04.
                    diag = res.get("diagnostics")
                    if isinstance(diag, dict):
                        compact = {}
                        for k in (
                            "counters",
                            "cache_hits",
                            "cache_misses",
                            "mlm_passes",
                            "masked_rows",
                            "projection_positions",
                            "digit_routed",
                        ):
                            if k in diag:
                                compact[k] = diag[k]
                        if compact:
                            rec["diag_compact"] = compact
                except Exception as exc:  # noqa: BLE001 - record engine failure honestly
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    failures += 1
                    rec = {
                        "id": r["id"],
                        "text": None,
                        "output_sha256": None,
                        "decision_sha256": None,
                        "status": "error",
                        "warnings": [],
                        "latency_ms": elapsed_ms,
                        "spans": [],
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                pass_rows.append(rec)
            wall_seconds = time.perf_counter() - pass_t0
            pass_summaries.append(
                {
                    "pass_index": p_idx,
                    "records": len(pass_rows),
                    "failures": failures,
                    "total_chars": total_chars,
                    "wall_seconds": wall_seconds,
                    "q_rec_per_s": len(pass_rows) / wall_seconds if wall_seconds > 0 else None,
                    "q_char_per_s": total_chars / wall_seconds if wall_seconds > 0 else None,
                    "latencies_ms": [x["latency_ms"] for x in pass_rows],
                }
            )
            if p_idx == 0:
                final_predictions = pass_rows

        peak_rss_mib = rss_to_mib(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        close_fn()
        children_peak_rss_mib = (
            rss_to_mib(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
            if spec["engine_type"] == "nemo_uk"
            else None
        )
        pred_path = args.output_dir / "predictions.jsonl"
        write_jsonl(pred_path, final_predictions)

        run_summary = {
            "config_id": spec["config_id"],
            "engine_type": spec["engine_type"],
            "inputs_file": str(args.inputs),
            "inputs_sha256": sha256_file(args.inputs),
            "predictions_file": str(pred_path),
            "predictions_sha256": sha256_file(pred_path),
            "record_count": len(final_predictions),
            "warmup_passes": args.warmup_passes,
            "measured_passes": args.measured_passes,
            "init_seconds": init_seconds,
            "init_peak_rss_mib": init_rss_mib,
            "peak_rss_mib": peak_rss_mib,
            "children_peak_rss_mib": children_peak_rss_mib,
            "passes": pass_summaries,
            "engine_meta": engine_meta,
            "env": _env_passport(args.threads, args.device),
        }
        (args.output_dir / "run_summary.json").write_text(
            json.dumps(run_summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    finally:
        close_fn()


if __name__ == "__main__":
    main()
