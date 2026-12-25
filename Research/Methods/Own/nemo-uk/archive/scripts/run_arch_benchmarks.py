"""One-command controlled ARCH-01 benchmark, four fresh subprocesses.

Use a new cache root for each experiment. The cold passes populate distinct
backend directories; cached passes reuse them. Never delete user caches.
"""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys

# Shared tools remain in the active repository.
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts"))
from run_tests import ROOT


def compare(mono, routed):
    for key in ("revision", "fingerprint", "profile", "repeat", "max_candidates", "pynini", "nemo"):
        if mono[key] != routed[key]:
            raise ValueError(f"Benchmark configuration differs: {key}")
    if [s["input"] for s in mono["samples"]] != [s["input"] for s in routed["samples"]]:
        raise ValueError("Benchmark inputs differ")
    rows = []
    limit = mono["max_candidates"]
    for a, b in zip(mono["samples"], routed["samples"]):
        x = {c["text"]: c["cost"] for c in a["candidates"]}
        y = {c["text"]: c["cost"] for c in b["candidates"]}
        costs_equal = sorted(x.values()) == sorted(y.values())
        exact = x == y
        cutoff_tie = False
        if len(x) == len(y) == limit and costs_equal:
            cutoff = max(x.values())
            cutoff_tie = ({t: c for t, c in x.items() if c < cutoff} ==
                          {t: c for t, c in y.items() if c < cutoff} and
                          all(x[t] == y[t] for t in x.keys() & y.keys()))
        rows.append({"input": a["input"], "exact": exact,
                     "cutoff_tie_compatible": cutoff_tie and not exact,
                     "compatible": exact or cutoff_tie,
                     "mono_median_s": a["median_s"], "routed_median_s": b["median_s"]})
    return {"samples": rows, "exact_count": sum(r["exact"] for r in rows),
            "compatible_count": sum(r["compatible"] for r in rows),
            "total": len(rows), "mono_first_pass_s": mono["first_pass_seconds"],
            "routed_first_pass_s": routed["first_pass_seconds"],
            "mono_peak_rss_bytes": mono["peak_process_rss_bytes"],
            "routed_peak_rss_bytes": routed["peak_process_rss_bytes"],
            "mono_far_bytes": sum(mono["cache_after"].values()),
            "routed_far_bytes": sum(routed["cache_after"].values()),
            "mono_median_of_sample_medians_s": statistics.median(r["mono_median_s"] for r in rows),
            "routed_median_of_sample_medians_s": statistics.median(r["routed_median_s"] for r in rows)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-root", type=Path, required=True, help="New or empty experiment directory")
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--profile", choices=("strict", "simplify", "expand", "legacy"), default="strict")
    p.add_argument("--repeat", type=int, default=10)
    a = p.parse_args()
    root = a.cache_root.expanduser().resolve()
    output = a.output_dir.expanduser().resolve()
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        p.error("Use a fresh empty cache root for a controlled cold experiment")
    if a.repeat < 1:
        p.error("repeat must be positive")
    root.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    summary_path = output / "comparison.json"
    summary_path.unlink(missing_ok=True)
    summary = {}
    for condition in ("cold", "cached"):
        reports = {}
        for backend in ("monolithic", "routed"):
            path = output / f"{backend}-{condition}.json"
            subprocess.run([sys.executable, str(Path(__file__).resolve().with_name("benchmark_arch.py")),
                            "--backend", backend, "--profile", a.profile,
                            "--cache-dir", str(root / backend), "--repeat", str(a.repeat),
                            "--output", str(path)], cwd=ROOT, check=True)
            reports[backend] = json.loads(path.read_text(encoding="utf-8"))
        summary[condition] = compare(reports["monolithic"], reports["routed"])
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for condition, row in summary.items():
        print(f"{condition}: {row['exact_count']}/{row['total']} exact; "
              f"{row['compatible_count']}/{row['total']} compatible")
    print(f"Comparison: {summary_path}")
    return 0 if all(r["compatible_count"] == r["total"] for r in summary.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
