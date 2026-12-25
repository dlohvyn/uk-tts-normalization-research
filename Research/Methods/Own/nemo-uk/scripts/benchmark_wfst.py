"""Measure fresh-process graph preparation and warm sentence WFST stages.

Run each profile in a separate process. No cache means compile; with a cache
directory the first run may compile/write, the second may load. No graph
construction inside the measured warm loop. Timings are wall-clock seconds.
"""
import argparse
from dataclasses import asdict
import resource
import sys
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import statistics
from time import perf_counter

import pynini
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
from nemo_text_processing.text_normalization.uk.reading_policy import ReadingProfile
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    _raw_classifier, _candidate_verbalizer, _classifier_profile, _cache_path,
    extract_candidates, MAX_CANDIDATES,
)
from run_tests import revision, package_version, ROOT

SAMPLES = [
    "Зараз 09:30.",
    "Я прочитав 25 книжок.",
    "Маса 2½ кг, ціна 1,50 грн.",
    "1,5 млн",
    "3/4 млн",
    "5–7 кг",
    "2,5 млн грн",
    "Маса 2½ кг, сума 1,5 млн грн, час 09:30.",
]


def timed(fn):
    start = perf_counter()
    value = fn()
    return value, perf_counter() - start


def summary(values):
    return {"median_s": statistics.median(values), "min_s": min(values),
            "max_s": max(values)}


def graph_stats(graph):
    return {"states": graph.num_states(),
            "arcs": sum(graph.num_arcs(s) for s in graph.states())}


def peak_rss_bytes():
    # Darwin reports bytes; Linux reports KiB. Do not guess other platforms.
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return int(value)
    if sys.platform.startswith("linux"):
        return int(value) * 1024
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=[p.value for p in ReadingProfile], default="strict")
    parser.add_argument("--cache-dir")
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--max-candidates", type=int, default=8)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeat < 1 or not 1 <= args.max_candidates <= MAX_CANDIDATES:
        parser.error("positive repeat and max-candidates in 1..128 required")
    profile = ReadingProfile(args.profile)
    path = _cache_path(args.cache_dir)
    effective = _classifier_profile(profile)
    ident = fingerprint()
    keys = ["raw_classifier_" + effective.value, "candidate_verbalizer_" + profile.value]
    exists = {key: (Path(path) / f"uk_tn_{key}_{ident}.far").is_file()
              if path else False for key in keys}
    classifier, classifier_s = timed(lambda: _raw_classifier(effective, path))
    verbalizer, verbalizer_s = timed(lambda: _candidate_verbalizer(profile, path))
    results = []
    for raw in SAMPLES:
        timings = {stage: [] for stage in ("classification", "lattice", "top_k", "total")}
        def once():
            start = perf_counter()
            tags, a = timed(lambda: rewrite.top_rewrite(
                pynini.accep(pynini.escape(raw)), classifier))
            lattice, b = timed(lambda: rewrite.rewrite_lattice(
                pynini.accep(pynini.escape(tags)), verbalizer))
            candidates, c = timed(lambda: extract_candidates(lattice, args.max_candidates))
            return candidates, (a, b, c, perf_counter() - start)
        once()  # one unmeasured warm-up for each input
        for _ in range(args.repeat):
            candidates, times = once()
            for stage, value in zip(timings, times):
                timings[stage].append(value)
        results.append({"input": raw, "input_chars": len(raw),
                        "candidate_count": len(candidates), "top": candidates[0].text,
                        "candidates": [asdict(c) for c in candidates],
                        "timings": {k: summary(v) for k, v in timings.items()}})
    sizes = {}
    if path:
        for key in keys:
            file = Path(path) / f"uk_tn_{key}_{ident}.far"
            if file.is_file():
                sizes[key] = file.stat().st_size
    classifier_stats = graph_stats(classifier)
    verbalizer_stats = graph_stats(verbalizer)
    report = {
        "utc": datetime.now(timezone.utc).isoformat(), "revision": revision(ROOT),
        "platform": platform.platform(), "python": platform.python_version(),
        "pynini": package_version("pynini"), "nemo": package_version("nemo-text-processing"),
        "profile": profile.value, "cache_dir": path, "cache_files_preexisted": exists,
        "grammar_fingerprint": ident, "far_sizes_bytes": sizes,
        "peak_process_rss_bytes": peak_rss_bytes(),
        "repeat": args.repeat, "max_candidates": args.max_candidates,
        "classifier_prepare_s": classifier_s, "verbalizer_prepare_s": verbalizer_s,
        "classifier_graph": classifier_stats, "verbalizer_graph": verbalizer_stats,
        "samples": results,
    }
    output = args.output or ROOT / "outputs" / f"benchmark-{profile.value}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Classifier preparation: {classifier_s:.3f} s")
    print(f"Verbalizer preparation: {verbalizer_s:.3f} s")
    for row in results:
        print(f"{row['timings']['total']['median_s'] * 1000:8.2f} ms  {row['input']}")
    print(f"Benchmark: {output}")


if __name__ == "__main__":
    main()
