# M06C-02a — Warm common DEV performance diagnostic

Compare B0/B1/B2/B3/H1 on exact same 185 no-lock CAL inputs.
N1 unavailable. Verify each method's saved prediction hashes and
require byte-identical output strings on every timed call.
B1 pinned package checksums and config; B2/B3/H1 runtime identity
and config match quality runs (documentation revision may differ).
No reference annotations read. No training, algorithm edits or TEST.

One fresh sequential process per method. Existing graph/model disk
cache, same cache and head paths/device arguments as quality runs.
Setup includes preflight/runtime creation or B1 archive/import,
not pure model load. First full seeded pass includes lazy preparation
and acts as warm-up. Three measured passes, same seeded permutation
per pass for all methods. Record median, nearest-rank p95, mean,
summed service seconds and service records/sec, actual device,
thread settings where applicable, provider setup, process peak RSS.
Synchronize MPS/CUDA around H1 calls. RSS is whole-process host
high-water mark, not accelerator memory. Output drift stops run.

    python tests/test_core_dev_performance.py
    python scripts/benchmark_core_dev_comparison.py --dissertation-root /Volumes/External/research/audio-research --cache-dir .cache/strict --repeats 3

Expected 5 contract tests; 555 warm samples/method. Existing quality
and ablation artifacts unchanged; separate numbered reports.
Use same actual CLI device/head/cache as existing quality comparison.
Run with minimal other workload. Fixed method order, one process per
method, repeated same surfaces; not empty-cache cold start, unique
surface workload, production throughput, or final statistical benchmark.
Further cache-condition, process-replicate and memory diagnostics
may be added separately if needed. Local execution pending.

## M06C-02a researcher-reported execution

All five methods completed 555 warm calls each, all matched saved
quality predictions. CPU B0/B1/B2/B3; MPS H1. Warm median/P95 ms:
B0 0.000125/0.000167, B1 0.794375/1.088334,
B2 0.980666/2.051542, B3 2.527792/23.340584,
H1 3.890291/44.480916. H1 84.586 service records/s,
904151040 bytes peak host RSS, first pass 16.235845 s.
Full results and limitations in CORE-DEV-CONSOLIDATED.md.
Latest unit-test count not separately reported. No independent
execution or retrieval of raw local artifacts.
