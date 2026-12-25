# ARCH-04 / HYBRID-00 — Candidate evidence, closed-set fallback, development metrics

Parent 26f6b12; Archive-13-18.zip: 1449/1449 full, 31/31 targeted,
977/977 comparison rows, 94/94 candidate coverage. Targeted 77.682 s,
full 127.018 s; full compile_far events 100.575 s, far_load 2.806 s,
compile_memory 9.617 s. Profile precompile 114.800 s, 6 workers,
one hit and five misses. No isolated warm inference benchmark.

## Scope

- Extend the existing audited runtime-only contracts.py and
  contextual_selection.py; no graph source or data changes. Same FAR
  fingerprint as parent when upstream environment and overlay match.
- Surface components: lossless observed digit/letter/space/other runs
  with absolute code-point offsets. Preserve width and raw separators;
  no inferred VALUE/UNIT roles or semantic validation. Candidate packet
  includes original span, class, interpretation, profile, declared locale,
  local context, source, path IDs, field, local cost and search-limit flags.
  Full grammar-level rule/morphology/reading-mode attribution still open.
- Closed-set fallback request only for typed abstained spans with at
  least two distinct supported semantic/readout options and eligible
  reasons. Explicit evidence restricts options. Unclassified spans,
  unavailable requested classes and protected invalid compounds remain
  unchanged; do not route to provider. No invented cross-class weights.
  Request budgets defer whole packets rather than silently cut options.
- Provider protocol accepts tuple of packets and returns request and
  candidate IDs or explicit abstention. Request hash binds packet
  contents, not a permanent dataset ID. Invalid/partial/duplicate batch
  or provider failure preserves previous selection. No free text output,
  automatic repair, actual model connection or network access. Provider
  is optional; default produces requests for inspection only.
- evaluate_contextual.py: development-only fixture with explicit offsets,
  class/mode/text acceptance and separate preserve targets. Report
  primary boundary and hypothesis recall, class/mode and candidate recall,
  selection coverage, selective accuracy, conditional selection success,
  end-to-end span success, preservation and exact sentence success.
  Denominators explicit; null for undefined rates. Conditional selection
  success counts abstention as failure among reachable targets; selective
  accuracy uses selected normalizable targets. These metrics are a smoke
  test, not independent corpus accuracy or full span precision/recall.
  Fixture contains manually authored cases, including natural contexts
  not handled by label rules. Do not tune or represent as independent TEST.
- Deferred PROTECTED-01: distinguish invalid logical domain, noncanonical
  valid representation, unsupported valid form, unresolved class and
  ordinary PLAIN. Add explicit validation reason/status and per-class
  policies before allowing any repair. Do not auto-carry, infer a date,
  repair digits or pass all unclassified text to a neural model.

## Verify

    python scripts/run_tests.py --target tests/test_fallback.py --output-dir outputs/arch04 --cache-dir .cache/regression
    python scripts/run_tests.py --cache-dir .cache/regression
    python scripts/fallback_plan.py 'Тривалість: 2:30.' --cache-dir .cache/regression
    python scripts/evaluate_contextual.py --cache-dir .cache/regression

Expected 23 new tests; 1472 full tests. No recompile flag needed
unless the existing cache is missing. Runtime verification pending.
Next: real model adapter with explicit structured-output response
validation and batch limits, selection-only comparison against
reference selector on DEV, then separate independent TEST.

Batch validation also checks the request content hash, context, components,
limit flags, duplicate spans and complete response coverage. Two-span
atomic failure and tampered context regression tests added.
