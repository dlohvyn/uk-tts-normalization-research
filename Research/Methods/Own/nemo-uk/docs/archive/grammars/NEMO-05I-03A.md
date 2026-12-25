# NEMO-05I-03A — Shared numeric scales and ranges

Source: Baseline v1.0 (2026-12-12), CARDINAL §§2–4, DECIMAL and FRACTION
§4, RP-01/RP-03. This is an engineering subset, not complete coverage or
linguistically approved gold. Previous 5fbb587 checkpoint: 781/781 tests,
519/519 normalization comparisons, 76/76 candidate coverage; 43.405 s.

## Scope

- Strict/simplify/expand: numeric CARDINAL, DECIMAL, FRACTION with Ukrainian
  scale markers тис., млн, млрд, трлн, separated by horizontal whitespace.
  Preserve numeric representation and noun agreement; formal decimal/fraction
  scale readings use the genitive singular of the scale noun.
- Compact U+2013 en-dash ranges: unsigned integer–integer, integer–decimal,
  decimal–integer, decimal–decimal, integer–fraction, fraction–integer,
  fraction–fraction (including mixed bounds). Range class follows numeric
  representations. Decimal–fraction mixtures remain unresolved.
- Shared scale: apply the scale to both bounds, repeating its spoken noun to
  make scope explicit. Use an em dash as a pause; do not insert unconditional
  від/до or infer external case. No sorting, sign inference, range expansion,
  or independent endpoint scale resolution. This reading style is provisional.
- EXPAND profile: STRICT primary plus positive-cost exact integral expansion
  candidates for scaled CARDINAL, DECIMAL and simple FRACTION only. This
  profile does not imply SIMPLIFY_VALUE. Decimal expansion excludes written
  trailing zeros per RP-03. Long division checks final remainder zero for
  simple fractions with denominator in EXPANSION_DENOMINATORS. Other
  denominators and mixed fractions retain their formal readings.
- Expansion output bounded by existing CARDINAL domain (0..999999999999).
  трлн marker supported structurally; full unscaled trillion grammar and
  larger expansion still outstanding. No rounding or binary floats.
- Legacy runtime and previous regression cases unchanged except one prior
  strict deferred case (2½ млн) promoted to a positive scale test.
- Scaled/ranged MONEY/MEASURE/DURATION remain protected where recognized.
  No new semiotic classes, dataset edits or dependencies. Full locale aliases,
  contextual morphology, signed ranges, range order semantics, sentence-final
  scale abbreviation punctuation, class/span ambiguity remain open.

## Implementation

scales.tsv is the shared lexicon. scales.py provides reusable scale bound
relations and finite-state exact expansion. Decimal shifting uses string
transduction; fraction division uses remainder states with only remainder
zero final. Ranges use compositional bound relations. Policy selects eligible
graphs before candidate extraction. Existing sentence API accepts profile
"expand"; CLI discovers the new profile automatically.

## Validation

python scripts/run_tests.py
python scripts/sentence_candidates.py '1,5 млн' --profile expand --show-tags
python scripts/sentence_candidates.py '½–¾ млн' --profile strict --show-tags

Verify positive/negative domains, class tags, exact alternative eligibility and
legacy isolation. No independent TEST tuning. Runtime validation pending.
Next: NEMO-05I-03B reuse for MONEY/MEASURE/DURATION and larger magnitude support
before proceeding to composite quantities.
