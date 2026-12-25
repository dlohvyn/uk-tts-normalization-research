# ARCH-01A/B/D — Class-routed WFST prototype and explicit hypotheses

Reference baseline d98a31c (CORE-02), verified Archive-13-14.zip:
1348/1348 full tests, 967/967 comparisons, 94/94 candidate coverage.
49/49 targeted tests in 4.123 s. Six-worker cold compilation 124.324 s;
six FARs 471871868 bytes; full regression 114.049 s including additional
lazy locale/DATE builds. Baseline remains the existing public sentence API.
No grammar/policy changes or independent TEST modifications.

## Architecture

- contracts.py: immutable token/span objects, Python code-point offsets
  derived by monotone exact matching of original classifier surfaces.
  No Unicode normalization. Handle dual-use final abbreviation dot.
  Plain/protected name tokens are UNCLASSIFIED, not verified PLAIN.
  These are runtime contracts, not changes to frozen TN-DATASET-SCHEMA.
  Optional component roles/features and reading-mode provenance not inferred.
  Existing quote/tag serialization limitations remain; alignment fails closed.
- class_routed.py: use existing raw classifier and existing localized/ISO
  routing. Prepare only required class-specific weighted WFST relations.
  Persistent FAR keys class + effective profile + fingerprint. Share
  identical nonlegacy class relations: EXPAND differs only for numeric
  scale classes, SIMPLIFY only MONEY within the existing registry.
  LEGACY isolated. LRU bounded by count, not bytes; shared primitive
  caches may retain RAM. No guarantee of lower peak RSS.
- For each token compose its complete output lattice. Concatenate lattices
  with the same single-space reconstruction convention as baseline; then
  apply global unique shortest-path extraction. No per-span Top-K pruning
  or explicit Cartesian-product expansion. Costs conditional on fixed
  classification; ties at cutoff may differ. Original text offsets are
  exposed, but baseline-compatible whitespace behavior is retained;
  exact original-whitespace reconstruction is a separate experiment.
- Explicit probe_span: caller supplies boundaries and class shortlist.
  Includes DIGIT explicit reading and positional HM/HMS/MS; explicit locale
  routes numeric/date interpretations. Unsupported hypotheses omitted,
  not negative annotations. Costs are within each hypothesis, not
  comparable probabilities across classes. No contextual ranking, no
  automatic alternative segmentation. Automatic hypotheses (ARCH-01C)
  and structured components are still outstanding.
- archive/scripts/benchmark_arch.py measures first pass and warm per-input latency,
  peak process RSS, artifact sizes, and weighted candidates for comparison
  on 18 fixed development examples. Use separate fresh cache directories
  for cold, then repeat for cached. Not a corpus benchmark or gold accuracy.
  No inference backend default changed.

## Verify

    python scripts/run_tests.py --target tests/test_class_routed.py --output-dir outputs/arch01 --cache-dir .cache/regression
    python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression
    python scripts/class_routed.py '2:30' --probe time duration --cache-dir .cache/regression
    python archive/scripts/benchmark_arch.py --backend monolithic --cache-dir .cache/arch-mono --output outputs/arch-mono-cold.json
    python archive/scripts/benchmark_arch.py --backend routed --cache-dir .cache/arch-routed --output outputs/arch-routed-cold.json

Repeat benchmarks with same cache directories and distinct output names.
Targeted test uses monolithic baseline too; initial run may prepare both.
Expected 36 new tests, 1384 full tests. No Pynini runtime validation
in authoring environment. Next: assess equivalence/cost/memory; automatic
alternate span/class hypotheses and contextual selector.

## Consolidated benchmark invocation

    python archive/scripts/run_arch_benchmarks.py --cache-root .cache/arch01-experiment --output-dir outputs/arch01-bench

Four fresh processes, two cold builds and two cached executions. Use a
new empty cache root; existing directories are not deleted. comparison.json
checks weighted output equality, separately identifies compatible cutoff ties,
and reports first-pass time, warm sample medians, peak RSS and artifact bytes.
A tie-compatible result is not proof of exhaustive candidate equivalence.
Both backends still use the same monolithic raw classifier. The cold cache
comparison deliberately includes its construction for both. All benchmark
results are development evidence, not independent TEST accuracy.
