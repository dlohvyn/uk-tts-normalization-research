# ARCH-03 — Contextual selection reference / PERF-09

Parent 653428d, Archive-1-15.zip: 1418/1418 full tests, 34/34 targeted,
967/967 normalization comparisons, 94/94 candidate coverage. Targeted
77.274 s, full 132.265 s. Six-worker profile build 117.289 s: one cached
STRICT classifier and five misses, not a pure cold benchmark. During
full regression compile_far events total 107.438 s, compile_memory
8.990 s, far_load 2.768 s. No warm inference benchmark in archive.

## Method

- Separate opt-in contextual_selection.py. Selector protocol receives
  text, original primary span and exact-boundary alternatives. Select
  only existing candidate IDs; validate every choice. No changes to
  grammar relations, baseline backends or independent TEST.
- Small anchored label rules (explicit colon/equals): code -> DIGIT,
  count -> CARDINAL, clock -> TIME, duration -> DURATION, date/fraction
  distinction for slash with available locale-specific hypothesis.
  HM/HMS/MS require explicit format or uniquely available interpretation.
  Limit evidence to relevant surface families; do not reinterpret
  complete quantities through an unrelated label.
- Ambiguous semantic classes/modes without evidence, missing requested
  interpretation, lexical alternatives or equal-cost verbalizations
  -> abstain, preserve original. Unclassified spans tracked separately;
  not PLAIN, not all necessarily fallback requests. Unique typed
  default uses minimum WFST cost within its relation, not morphology
  inference or a probability. Prefer primary relation where available.
  No automatic selection across different span boundaries yet.
- Use original-context reconstruction (ARCH-02). Selector may be
  replaced by statistical/neural component with same contract.
  No generated free-text edits, invented class weights or LLM calls.
  Rule evidence is provisional engineering reference, not gold.
- PERF-09: explicit exact-path exclusion list for audited runtime-only
  modules. New/unknown files and all grammar/lexical resources remain
  fingerprinted. One-time cache invalidation on this revision; later
  selector/hypothesis-only changes reuse FARs. Do not exclude a new
  graph-building dependency. Dependency versions still hashed; keep
  upstream checkout fixed. No runtime speedup measured.

## Verify

    python scripts/run_tests.py --target tests/test_contextual_selection.py --target tests/test_grammar_fingerprint.py --output-dir outputs/arch03 --cache-dir .cache/regression
    python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression
    python scripts/contextual_normalize.py 'Код: 25. Час: 2:30.' --cache-dir .cache/regression --show-analysis

Expected: 29 selector tests + 2 fingerprint tests = 1449 full tests.
Runtime verification pending. Next: structured candidate attributes,
fallback request construction and selection metrics (class/mode recall,
conditional ranking accuracy, abstention/coverage, reconstruction);
then independent evaluation. Scope consistent with approved FA-02,
FA-03, FA-04: unresolved cases separate, alternatives policy-bound,
evaluate span/class/reading/reconstruction separately.
