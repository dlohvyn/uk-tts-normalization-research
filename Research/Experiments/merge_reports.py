"""Merge completed config runs from multiple run directories into one report.

Copies completed config folders (run_summary.json, predictions.jsonl, inits/),
verifies matching inputs_sha256 and exact record counts/ID alignment, and runs
evaluate.py post-hoc with the locked paired group bootstrap settings.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

EXPERIMENTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXPERIMENTS_DIR.parents[1]
sys.path.insert(0, str(EXPERIMENTS_DIR))

from evaluate import evaluate_run_dir  # noqa: E402
from metrics import load_jsonl  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split",
        required=True,
        choices=("core_text_only", "core_metadata_aware", "extension_test"),
    )
    parser.add_argument("--sources", type=Path, nargs="+", required=True, help="Source run directories (later overrides earlier on duplicate config IDs)")
    parser.add_argument("--configs", nargs="+", help="Optional subset of config IDs to include")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument(
        "--protocol",
        type=Path,
        default=REPO_ROOT / "Research/Data/Specifications/pre_test_protocol_v1.json",
    )
    parser.add_argument("--bootstrap-resamples", type=int)
    args = parser.parse_args()

    allow = set(args.configs) if args.configs else None
    selected: dict[str, tuple[Path, dict]] = {}
    for src in args.sources:
        if not src.is_dir():
            raise FileNotFoundError(f"Source directory not found: {src}")
        for sub in sorted(p for p in src.iterdir() if p.is_dir()):
            sum_file = sub / "run_summary.json"
            pred_file = sub / "predictions.jsonl"
            if not (sum_file.is_file() and pred_file.is_file()):
                continue
            summary = json.loads(sum_file.read_text(encoding="utf-8"))
            cid = summary["config_id"]
            if allow is not None and cid not in allow:
                continue
            selected[cid] = (sub, summary)

    if not selected:
        raise RuntimeError("No completed configs found in provided --sources.")

    # Verify identical input hashes & ID sets across all merged configs.
    ref_cid, (_, ref_sum) = next(iter(selected.items()))
    ref_sha = ref_sum["inputs_sha256"]
    ref_count = ref_sum["record_count"]
    for cid, (_, sm) in selected.items():
        if sm["inputs_sha256"] != ref_sha:
            raise RuntimeError(
                f"inputs_sha256 mismatch for {cid} ({sm['inputs_sha256']}) vs {ref_cid} ({ref_sha})"
            )
        if sm["record_count"] != ref_count:
            raise RuntimeError(
                f"record_count mismatch for {cid} ({sm['record_count']}) vs {ref_cid} ({ref_count})"
            )

    if args.out_dir.exists():
        shutil.rmtree(args.out_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    provenance = {}
    ref_ids = None
    for cid in sorted(selected):
        src_dir, sm = selected[cid]
        ids = [r["id"] for r in load_jsonl(src_dir / "predictions.jsonl")]
        if ref_ids is None:
            ref_ids = ids
        elif ids != ref_ids:
            raise RuntimeError(f"Prediction ID order mismatch for {cid} vs first config.")
        dst = args.out_dir / cid
        shutil.copytree(src_dir, dst)
        provenance[cid] = {
            "source_run_dir": str(src_dir.parent),
            "predictions_sha256": sm["predictions_sha256"],
            "warmup_passes": sm["warmup_passes"],
            "measured_passes": sm["measured_passes"],
        }

    (args.out_dir / "merge_manifest.json").write_text(
        json.dumps(
            {
                "split": args.split,
                "inputs_sha256": ref_sha,
                "record_count": ref_count,
                "configs": provenance,
            },
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    report = evaluate_run_dir(
        args.out_dir, args.split, args.protocol, resamples_override=args.bootstrap_resamples
    )
    print(f"Merged {len(selected)} configs into {args.out_dir / 'report.md'}")
    for cid, c in report["configs"].items():
        q = c["quality"]
        print(f"  {cid}: N={q['records']} EM={q['em']:.4f} err={q['failures']} passes={provenance[cid]['measured_passes']}")


if __name__ == "__main__":
    main()
