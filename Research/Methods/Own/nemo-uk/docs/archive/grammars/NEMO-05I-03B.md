# NEMO-05I-03B — Composite scale/range and performance instrumentation

Baseline bebf0eb: 846/846 tests, 558/558 recorded output comparisons,
86/86 candidate expected-coverage checks, 113.339 s (Darwin arm64).
The first scale expansion and fraction tests took 29.310 and 19.352 s.
These timings include setup, not isolated inference; warm scale tests also
take nontrivial time. Compare fresh-process initialization and warm stages.

## Grammar scope

STRICT/SIMPLIFY/EXPAND: MONEY, MEASURE, DURATION with one recognized unit
or currency and shared numeric scales (including compact shared-scale ranges).
Scale noun agreement is inherited; external unit uses genitive plural.
Compact unscaled integer ranges repeat the unit at both endpoints.
Explicit currency prefixes/suffixes supported, ambiguous dollar sign excluded.
Percent/Celsius scaling, signed and spaced ranges, unscaled decimal/fraction
quantity ranges, multi-unit scaled quantities, scale expansion for quantities
and larger unscaled CARDINAL magnitudes remain deferred. Range speech style
is provisional. No conversion, inferred prepositions or sorting.
LEGACY remains unchanged. Six former strict passthrough cases become supported
positive tests; independent TEST unchanged.

## Performance

- Profile verbalizer LRU capacity matches the four profiles; EXPAND shares
  the strict unscaled MONEY grammar. Shared scale graph is factored before
  the suffix lexicon. No measured speedup claim until local benchmark.
- Optional cache_dir on sentence APIs and --cache-dir on candidate CLI.
  Existing content fingerprint and profile-specific FAR keys; no additional
  global optimization of the multi-output candidate verbalizer before export.
  Keep cache directories separate by upstream checkout. Default remains
  memory-only (no new disk side effects).
- scripts/benchmark_wfst.py measures preparation, warm classification,
  candidate lattice composition and Top-K extraction separately. JSON includes
  state/arc counts, environment, profile, repetition count, cache status.
  Run separately for each profile and cache condition; preparation includes
  shared grammar builds, not pure FAR I/O. Import time is not included.
- Regression Markdown includes ten slowest JUnit cases.
- FAR roundtrip tested on a small multi-output relation; full profile cache
  behavior and performance need local runs. Do not benchmark emulated vs native
  environments as equivalent. Timing assertions deliberately avoided.

Run:
    python scripts/run_tests.py
    python scripts/benchmark_wfst.py --profile strict --repeat 5 --output outputs/bench-strict-cold.json
    python scripts/benchmark_wfst.py --profile strict --cache-dir .cache/uk-benchmark --output outputs/bench-strict-cache-1.json
    python scripts/benchmark_wfst.py --profile strict --cache-dir .cache/uk-benchmark --output outputs/bench-strict-cache-2.json
    python scripts/benchmark_wfst.py --profile expand --repeat 5 --output outputs/bench-expand-cold.json

For a clean cache-miss measurement choose a new empty cache directory.
No independent corpus evaluation or runtime verification of this change yet.
Next: measure/optimize bottlenecks before larger cardinal magnitude and
composite quantity expansion (NEMO-05I-04).
