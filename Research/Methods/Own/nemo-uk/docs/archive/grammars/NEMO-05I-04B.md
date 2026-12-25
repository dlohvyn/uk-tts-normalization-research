# NEMO-05I-04B / PERF-06 — Explicit DURATION and regression preparation

Baseline Archive(10).zip, a011389, Darwin arm64, Python 3.11.14,
Pynini 2.1.7, NeMo 1.1.0: 918/918 tests, 617/617 comparisons,
86/86 candidate coverage, 209.518 s. First multi-profile test
108.693 s and first STRICT test 72.839 s (86.6% of total);
MONEY composite module sums to 0.122 s. JUnit includes initialization.

## DURATION
Source: approved DURATION.md §§1–6. Eight units: year, month, week, day,
hour, minute, second, millisecond; selected UA forms and international
aliases. Exclude р. and m (ambiguous DATE/MEASURE). Nonlegacy profiles:
canonical unsigned integers and isolated formal decimals/fractions.
Decimal reading without conjunction follows the class examples.
Ordered multi-unit integers use a factored optional suffix chain,
not power-set enumeration. Subordinate minute/second 0..59, ms 0..999.
Leading quantities retain CARDINAL domain. No calendar conversion,
carry, signed or fractional multi-unit compositions. Guards preserve
recognized malformed complete runs. Legacy unchanged. Existing
scaled/ranged duration subset stays in place. New calendar ranges,
HM/HMS/MS, contextual case, natural variants and final abbreviation
punctuation deferred. Lexical forms provisional.

## PERF-06
- Bounded noun-agreement LRU cache, independent copies for callers;
  avoid redundant optimize of already optimized preserving scale graph.
  Cold speedup not measured; extra RAM retention possible.
- Optional --cache-dir .cache/regression: first run compiles and saves,
  repeat unchanged source loads FARs. Source fingerprint invalidates
  artifacts on grammar changes. Default memory-only retained.
- UK_TN_SENTENCE_CACHE_DIR supplies default sentence API cache path,
  explicit cache_dir overrides. Runner sets it for cached runs.
- Record graph preparation events (compile_memory, compile_far, far_load)
  in outputs/grammar-preparation.jsonl and report table. Includes shared
  primitive compilation and optional FAR I/O, not warm latency.
- Keep cache separate by upstream checkout/runtime. First cache miss
  may be slower; every regression assertion still runs.
- Expected 961 tests (918 + 43 DURATION + 1 cache - 1 superseded case).
  No independent TEST edits. Local runtime verification pending.

## Verify
    python scripts/run_tests.py --cache-dir .cache/regression
    python scripts/run_tests.py --cache-dir .cache/regression
    python scripts/sentence_candidates.py '2,5 год' --profile strict --show-tags --cache-dir .cache/regression

Archive first outputs before rerunning (reports overwritten). Default
python scripts/run_tests.py remains memory-only for clean compilation.
Next: MEASURE compound/composite coverage (05I-04C).
