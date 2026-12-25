# NEMO-05I-05C2 / 06 / PERF-08 / 07 — Consolidated Core checkpoint

Parent 8a1eb99: Archive-13-10.zip, 1201/1201 tests, 850/850 recorded
comparisons, 91/91 candidate coverage; cached regression 50.680 s.
Four-worker cold compilation 127.649 s, six misses, 468846576 bytes.
Six FAR loads total ~2.316 s. First explicit DATE/period test 12.838 s:
isolated graphs still compile. These are regression observations, not
corpus accuracy or controlled performance measurements.

## Changes

- ISO YMD recognition remains WFST; public strict sentence/explicit DATE
  paths reorder only recognized ISO components into DMY before verbalization.
  Raw classification and legacy native WFST preserved. Direct date_graph()
  and date_format_graph() relations retain original ISO output; use read_date()
  for policy-compliant ordering. This is a bounded procedural routing adapter,
  not a claim that the entire method is a single pure transducer.
- Optional sentence format_locale uk-UA/en-GB/en-US adds a DATE-only
  recognition relation to an on-demand raw classifier. Default None does
  not infer slash-date order. Only full slash dates and English month
  expressions are added; two-field slash remains FRACTION automatically.
  Locale-tagged DATE fields route through cached explicit DATE WFST to
  an internal prepared field of the shared candidate verbalizer. No duplicate
  full verbalizer per locale. Other classes retain their original input
  notation; this is DATE format routing, not global locale coverage.
  Raw tags retain original surface. The serialized token adapter requires
  existing well-formed token stream; malformed serialization raises rather
  than altering arbitrary text. This does not solve general quote escaping.
- Separate strict lexical registries extend graphic abbreviations, initials,
  established letter-symbol names and selected acronyms. No automatic
  arbitrary uppercase classification. Explicit SPELL_LETTERS supports
  upper/lowercase and spaced sequences for known script. Explicit semantic
  symbol reading for punctuation-like signs, KEEP explicitly distinct from
  successful normalization. Yen/yuan standalone label is provisional,
  no currency selection. No guessed names. Context-dependent abbreviation
  inflection, compound-word inner span splitting (PIN-код), mixed-script
  classification and English lexical policies remain unresolved.
- Explicit DATE graph cache uses content fingerprint and same cache directory.
  Separate locale classifiers/DATE graphs compile lazily on first use and
  add extra memory/disk cost; standard six-profile precompile unchanged.
  No measured speedup for new adapters.
- Targeted tests and separate report directories; full regression runner
  can precompile with --compile-jobs then run all tests in one invocation.
  New isolated test module avoids sentence-wide compilation. Targeted
  results must not be confused with complete regression results.
- Updated 53 rows in CORE-COVERAGE.csv against validated batches
  plus new code. Status counts {"R":39,"P":136,"M":15,"C":2}. R/P/M/C continue
  as representative/partial/missing/conflict, not accuracy. Conservative
  partial coverage labels retained where context or independent validation
  absent. Remaining outdated rows need full cross-class review. No independent
  TEST changes, no new dependencies.

## Verify

    python scripts/run_tests.py --target tests/test_core_local.py --output-dir outputs/targeted --cache-dir .cache/regression
    python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression
    python scripts/sentence_candidates.py '03/04/2026' --format-locale en-US --cache-dir .cache/regression --show-tags
    python scripts/sentence_candidates.py '2026-03-04' --cache-dir .cache/regression --show-tags

Run full regression only once after grouped changes. Local verification pending.
The first full run may include additional locale-specific classifier builds;
subsequent runs reuse them. Next: verify then audit remaining high-priority
Core gaps (ORDINAL, cardinal magnitudes, input numeric locales, contextual
ambiguity, lexical span boundaries), and plan class-specific candidate routing.

## Final preparation refinements

Reuse the projected raw numeric tagger union across on-demand locale
classifiers within a process. Only the localized DATE branch and sentence
wrapper need additional composition. This is not a measured speedup.
Preparation logs for precompilation and tests are separate, and stale
regression artifacts are cleared before compilation so a failed build
cannot be confused with a prior PASS. Skip DATE token parsing entirely
when no localized or ISO field requires routing.
