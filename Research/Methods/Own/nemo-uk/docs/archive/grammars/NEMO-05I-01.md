# NEMO-05I-01 — Reading policy infrastructure (partial implementation)

Sources: approved methodology 2026-12-12, TN-GENERATOR-READING-POLICIES.md
RP-01, RP-04, RP-05, RP-06; classes/MONEY.md §§5–6; classes/MEASURE.md.
MONEY examples are candidate readings, not independently validated gold.

## API and compatibility

- `normalize_sentence(text, profile="strict")`: new top-one WFST interface.
- `generate_sentence_candidates(text, max_candidates=32, profile="strict")`
  and `classify_sentence(text, profile="strict")`: explicit profile argument.
  Existing Python APIs and native upstream Normalizer keep LEGACY defaults,
  to preserve the validated regression baseline. The CLI defaults to STRICT
  and includes policy metadata; select --profile legacy to reproduce old output.
- STRICT: preserve explicit precision and structure for implemented money
  grammar, disable quarantined MEASURE separator alternatives.
- SIMPLIFY: same primary output, plus positive-cost exact alternatives for
  money; never round. Not a request to choose the simplified candidate.
- LEGACY: existing grammar and candidate behavior unchanged.
- ReadingRule describes the mode, simplification requirement and quarantine.
  Eligibility is applied when composing WFST relations, before Top-K extraction.
  Sentence Candidate still contains text/cost only, not per-span mode provenance.
  Caches are keyed by effective profile, not global mutable settings.
- Strict is a **partial** policy implementation for MONEY/MEASURE only, not a
  claim of full methodology compliance. No change to DIGIT/TIME classification,
  contextual ranking, EXPAND_VALUE, other lexical alternatives, or TEST corpus.

## MONEY behavior

Existing four currencies have two conventional fractional digits. For precision
2, default MONETARY_UNITS; FRACTIONAL alternative retains both digits.
For precision 1 or 3–6, default FRACTIONAL (reuse decimal graph without
conjunction, per MONEY §5.1). Exact simplification for precision 1 or 3–6
requires zero digits beyond the second; implementation is a finite-state
transduction, no floats. Zero component omission is an optional alternative
for conventional two-place amounts, with explicit sign preserved. No
automatic rounding, currency conversion or arbitrary precision.
Strict USD code uses долар США; bare dollar-sign amounts remain unresolved
unless later context provides the currency. EUR uses masculine agreement
per MONEY §6. Legacy currency registry and forms unchanged.

MEASURE: strict and simplify retain formal decimal and fraction readings;
separator-based compound candidate excluded before shortest-path extraction.
Standalone DECIMAL separator alternatives remain enabled per RP-04.

## Validation

Run the entire legacy and policy regression suite together.
New tests include precision 1/2/3/6, explicit zeros/signs, non-exact values,
quarantine, profile isolation, explicit USD, EUR, and unresolved '$'.
No modification of prior expected readings or independent TEST.
Runtime verification pending; unsupported preserved inputs are not successes
in a future end-to-end evaluation. No policy-specific FAR caching yet.

Next: NEMO-05I-02 shared fraction and digit primitives. Full policy metadata
at span/candidate level and class ambiguity remain future tasks.
