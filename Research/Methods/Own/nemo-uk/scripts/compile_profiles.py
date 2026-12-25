"""Opt-in multicore preparation of independent sentence FAR artifacts."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import multiprocessing
import os
from pathlib import Path
import sys
from time import perf_counter

PROFILES = ("legacy", "strict", "simplify", "expand")


def plan(profiles):
    """One classifier per effective profile, one verbalizer per requested profile."""
    classifiers = tuple(dict.fromkeys("legacy" if p == "legacy" else "strict" for p in profiles))
    return [("raw_classifier", p) for p in classifiers] + [
        ("candidate_verbalizer", p) for p in dict.fromkeys(profiles)]


def compile_task(task, directory):
    from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
    from nemo_text_processing.text_normalization.uk.reading_policy import ReadingProfile
    from nemo_text_processing.text_normalization.uk.sentence_candidates import (
        _raw_classifier, _candidate_verbalizer,
    )
    kind, name = task
    profile = ReadingProfile(name)
    key = kind + "_" + name
    ident = fingerprint()
    target = Path(directory) / f"uk_tn_{key}_{ident}.far"
    existed = target.is_file()
    start = perf_counter()
    build = _raw_classifier if kind == "raw_classifier" else _candidate_verbalizer
    graph = build(profile, directory)
    elapsed = perf_counter() - start
    return {"key": key, "pid": os.getpid(), "fingerprint": ident,
            "preexisted": existed, "seconds": elapsed, "states": graph.num_states(),
            "file": target.name, "size_bytes": target.stat().st_size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=list(PROFILES))
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    directory = str(args.cache_dir.expanduser().resolve())
    Path(directory).mkdir(parents=True, exist_ok=True)
    tasks = plan(args.profiles)
    jobs = min(args.jobs, len(tasks), os.cpu_count() or 1)
    if jobs > 2:
        print("Warning: each compiler process may consume several GB of RAM.", file=sys.stderr)
    start = perf_counter()
    if jobs == 1:
        results = [compile_task(task, directory) for task in tasks]
    else:
        # Spawn: no sharing of mutable FST objects across workers. Each task
        # writes a distinct content-addressed artifact through atomic export.
        with ProcessPoolExecutor(max_workers=jobs,
                                 mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = [pool.submit(compile_task, task, directory) for task in tasks]
            results = [future.result() for future in futures]
    wall = perf_counter() - start
    if len({r["fingerprint"] for r in results}) != 1:
        raise RuntimeError("Grammar sources changed during build")
    from run_tests import ROOT, revision
    report = {"revision": revision(ROOT), "jobs": jobs, "profiles": args.profiles,
              "utc": datetime.now(timezone.utc).isoformat(), "wall_seconds": wall,
              "tasks": results, "cache_dir": directory}
    target = args.output or ROOT / "outputs" / "compile-profiles.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {len(results)} artifacts with {jobs} worker(s) in {wall:.3f} s")
    print(f"Report: {target}")


if __name__ == "__main__":
    main()
