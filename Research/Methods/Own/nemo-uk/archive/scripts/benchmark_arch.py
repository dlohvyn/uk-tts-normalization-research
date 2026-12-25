"""Fresh-process comparison of monolithic and class-routed inference.

Same source, profile, sample inputs, K, cache condition. Each backend in
a separate process. Initial full pass includes lazy preparation; warm
passes include classification, routing and global candidate extraction.
"""
import argparse
import sys
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
from time import perf_counter

# Shared tools remain in the active repository.
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts"))
from benchmark_wfst import peak_rss_bytes
from run_tests import ROOT, revision, package_version
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
from nemo_text_processing.text_normalization.uk.sentence_candidates import generate_sentence_candidates
from nemo_text_processing.text_normalization.uk.class_routed import routed_candidates

SAMPLES = ["Привіт, світе!", "Я прочитав 25 книжок.", "1,50", "5-й", "2½",
           "007", "150 грн 25 коп.", "2 кг 500 г", "2026-03-04", "2:30 PM",
           "2 роки 3 місяці", "і т. д.", "H&M", "№", "1,5 млн",
           "Маса 2½ кг, ціна 1,50 грн, час 09:30.", "150 грн 125 коп.",
           "25 і 5-й"]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backend", required=True, choices=("monolithic", "routed"))
    p.add_argument("--profile", default="strict", choices=("strict", "expand", "simplify", "legacy"))
    p.add_argument("--cache-dir", type=Path, required=True)
    p.add_argument("--repeat", type=int, default=10)
    p.add_argument("--max-candidates", type=int, default=128)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.repeat < 1 or not 1 <= a.max_candidates <= 128:
        p.error("Invalid repetition or candidate limit")
    path = a.cache_dir.expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    ident = fingerprint()
    def files():
        return {f.name: f.stat().st_size for f in path.glob("*_" + ident + ".far")}
    before = files()
    def run(raw):
        options = dict(profile=a.profile, cache_dir=path, max_candidates=a.max_candidates)
        if a.backend == "routed":
            return routed_candidates(raw, **options).candidates
        return generate_sentence_candidates(raw, **options)
    start = perf_counter()
    first = [run(raw) for raw in SAMPLES]
    first_s = perf_counter() - start
    rows = []
    for raw, expected in zip(SAMPLES, first):
        times = []
        for _ in range(a.repeat):
            start = perf_counter()
            actual = run(raw)
            times.append(perf_counter() - start)
            if list(actual) != list(expected):
                raise RuntimeError("Backend changed output during repeated inference")
        rows.append({"input": raw, "candidates": [asdict(c) for c in expected],
                     "median_s": statistics.median(times), "min_s": min(times), "max_s": max(times)})
    after = files()
    report = {"revision": revision(ROOT), "fingerprint": ident, "backend": a.backend,
              "utc": datetime.now(timezone.utc).isoformat(), "pynini": package_version("pynini"),
              "nemo": package_version("nemo-text-processing"), "profile": a.profile,
              "repeat": a.repeat, "max_candidates": a.max_candidates,
              "first_pass_seconds": first_s, "peak_process_rss_bytes": peak_rss_bytes(),
              "cache_before": before, "cache_after": after, "samples": rows}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{a.backend}: first pass {first_s:.3f}s; report {a.output}")

if __name__ == "__main__":
    main()
