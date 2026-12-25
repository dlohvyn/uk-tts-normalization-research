# PERF-05 — Consistent graph preparation and deployment artifacts

## Measured baseline

User-supplied Archive-13-4.zip, extension 3baf9d9, Darwin arm64,
Python 3.11.14, Pynini 2.1.7, NeMo 1.1.0.
873/873 tests, 579/579 explicit comparisons, 86/86 candidate coverage
checks, 311.201 s suite duration (not inference).
Eight benchmark inputs, five repeats, K=8; one warm-up each.

| Mode | Preparation s (classifier + verbalizer) | Per-input median warm total ms range | Verbalizer states | Arcs |
|---|---:|---:|---:|---:|
| strict, no FAR | 53.428 | 629.86–643.25 | 6906490 | 8521511 |
| strict, FAR miss | 69.999 | 0.33–1.52 | 3437581 | 4261975 |
| strict, FAR hit | 0.677 | 0.33–1.42 | 3437581 | 4261975 |
| expand, no FAR | 75.464 | 819.27–834.26 | 8720246 | 10626961 |

The measured performance difference is primarily candidate lattice
composition, not Top-K extraction. Current upstream NeMo en/graph_utils.py
generator_main explicitly optimizes the input graph before exporting.
The pinned local source could not be retrieved externally; the observed
graph sizes and cache-miss warm results are consistent with this mechanism.
Reference: https://github.com/NVIDIA/NeMo-text-processing/blob/main/nemo_text_processing/text_normalization/en/graph_utils.py

## Changes

- Explicit prepare_graph: optimize then input-label arcsort once. Candidate
  graphs now take this path with or without persistent caching. Do not invoke
  functional determinization manually. Export the prepared relation directly
  with Pynini FAR; no hidden second optimize in exporter. If optimize=False
  is requested, it is respected in both paths (input sorting still applies).
- Cache keys automatically invalidate via source fingerprint. Keep the cache
  directory separate for each upstream checkout/environment; the fingerprint
  covers UK code/resources and dependency versions, not upstream source hash.
- No change to grammar domains, weights, linguistic policies or independent TEST.
  Weighted candidate regression checks include duplicate derivations and ties.
  Optimization can change tied Top-K cutoff choices; full candidate set and
  minimum weight must be preserved where exhaustively extracted.
- Benchmark includes full extracted candidates, fingerprint, FAR bytes and
  peak process RSS bytes (Linux/Darwin). RSS includes preparation and
  other process memory; not isolated warm working set.
- Precompile one profile per process with scripts/compile_grammars.py.
  Manifest records compatibility context, files, sizes, smoke output.
  Deploy FARs with matching source/runtime, not as a standalone portable model.
  Native upstream Normalizer API remains legacy. No production SLA claimed.

## Reproduce

    python scripts/run_tests.py
    python scripts/benchmark_wfst.py --profile strict --output outputs/bench-perf05-strict-cold.json
    python scripts/benchmark_wfst.py --profile strict --cache-dir .cache/perf05 --output outputs/bench-perf05-strict-cache-1.json
    python scripts/benchmark_wfst.py --profile strict --cache-dir .cache/perf05 --output outputs/bench-perf05-strict-cache-2.json
    python scripts/benchmark_wfst.py --profile expand --cache-dir .cache/perf05 --output outputs/bench-perf05-expand-cache-1.json
    python scripts/benchmark_wfst.py --profile expand --cache-dir .cache/perf05 --output outputs/bench-perf05-expand-cache-2.json

Use an empty cache directory for first cache-miss run. Compare graph counts,
candidate text/minimum cost, preparation and warm stage timings. No fixed
latency test thresholds. EXPAND optimization cost and peak RSS need local
measurement; if too large, consider per-class graph factoring/lazy composition
before expanding domains.

Production preparation example:
    python scripts/compile_grammars.py --profile strict --cache-dir .cache/uk-production
    python scripts/sentence_candidates.py '1,5 млн' --profile strict --cache-dir .cache/uk-production

## Gate

Run locally; no Pynini runtime available in authoring environment.
Validate 873 previous regression tests + 3 new cache-equivalence tests.
Then evaluate whether further performance work is necessary. Defer larger
cardinal domain and NEMO-05I-04 composite quantity expansion until verified.
