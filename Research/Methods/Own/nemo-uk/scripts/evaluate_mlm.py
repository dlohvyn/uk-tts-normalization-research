"""Compare pretrained MLM scoring modes on identical DEV fallback packets."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from time import perf_counter

from run_tests import ROOT, revision, package_version
from evaluate_contextual import evaluate_record, summarize
from mlm_resolver import LocalMLM, MODES, score_packet, choose_scored
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    normalize_contextual, plan_fallback, apply_fallback, FallbackResponse,
)
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", default="youscan/ukr-roberta-base")
    p.add_argument("--model-revision")
    p.add_argument("--device", choices=("auto", "cpu", "mps", "cuda"), default="auto")
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--max-tokens", type=int, default=128)
    p.add_argument("--min-margin", type=float, default=0.0)
    p.add_argument("--cache-dir")
    p.add_argument("--local-files-only", action="store_true")
    p.add_argument("--input", type=Path, default=ROOT / "data" / "lm-dev.jsonl")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    import math
    if not math.isfinite(a.min_margin) or a.min_margin < 0:
        p.error("min-margin must be finite and nonnegative")
    raw = a.input.read_bytes()
    records = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if not records or len({r["id"] for r in records}) != len(records):
        p.error("Nonempty unique records required")
    model = LocalMLM(a.model, revision=a.model_revision, device=a.device,
                     batch_size=a.batch_size, max_tokens=a.max_tokens,
                     local_files_only=a.local_files_only)
    base, modes, traces = [], {m: [] for m in MODES}, []
    analysis_seconds = scoring_seconds = 0.0
    for record in records:
        started = perf_counter()
        analysis, selection = normalize_contextual(record["text"],
            format_locale=record.get("format_locale"), cache_dir=a.cache_dir)
        plan = plan_fallback(analysis, selection)
        analysis_seconds += perf_counter()-started
        base.append(evaluate_record(record, analysis, selection))
        by_mode = {m: [] for m in MODES}
        for request in plan.requests:
            started = perf_counter()
            try:
                rows = score_packet(request, model)
                decisions = {m: choose_scored(rows, m, min_margin=a.min_margin) for m in MODES}
                traces.append({"record_id": record["id"], "request": asdict(request),
                               "rows": [{**r, "scores": asdict(r["scores"])} for r in rows],
                               "decisions": decisions})
            except ValueError as exc:
                decisions = {m: (None, None) for m in MODES}
                traces.append({"record_id": record["id"], "request": asdict(request),
                               "error": str(exc)})
            scoring_seconds += perf_counter()-started
            for m in MODES:
                by_mode[m].append(FallbackResponse(request.request_id, decisions[m][0]))
        for m in MODES:
            result = apply_fallback(analysis, selection, plan, by_mode[m])
            modes[m].append(evaluate_record(record, analysis, result))
    report = {"scope": "DEV_SMOKE_ONLY", "revision": revision(ROOT),
              "grammar_fingerprint": fingerprint(),
              "model": a.model, "model_revision": model.revision, "device": model.device,
              "torch": package_version("torch"), "transformers": package_version("transformers"),
              "dataset_sha256": hashlib.sha256(raw).hexdigest(), "input": str(a.input),
              "min_margin": a.min_margin, "batch_size": a.batch_size, "max_tokens": a.max_tokens,
              "load_seconds": model.load_seconds, "analysis_seconds": analysis_seconds,
              "scoring_seconds": scoring_seconds, "forward_batches": model.forward_batches,
              "masked_rows": model.masked_rows, "request_count": len(traces),
              "metrics": {"rule": summarize(base), **{m: summarize(rows) for m, rows in modes.items()}},
              "records": {"rule": base, **modes}, "trace": traces}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(report["metrics"], ensure_ascii=False, indent=2))
    print(f"Report: {a.output}")


if __name__ == "__main__":
    main()
