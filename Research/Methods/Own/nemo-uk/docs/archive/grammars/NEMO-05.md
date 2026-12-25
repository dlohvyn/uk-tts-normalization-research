# NEMO-05A/B — DIGIT and DECIMAL

## Registry contract

`uk/numeric_grammars.py` defines class name, token field, deterministic graph
factory and optional candidate graph factory. Both sentence modes use the same
registry, punctuation wrapper and classification weights. The candidate mode
projects the deterministic input domain, retains raw values, then expands them.
Candidate relations must have the same domain as their default graphs.
No Python regex rules or integer enumeration.

## DIGIT

- Standalone `digit_graph()`: 1–32 consecutive ASCII digits.
- Sentence classification: only 2–32 consecutive digits starting with zero.
- Explicit digit-by-digit reading of other numbers requires a future context policy.
- Signed leading-zero strings and malformed grouped runs remain protected.
- Leading zeros may indicate identifiers; the automatic reading is an experimental
  policy, not proof of the underlying semantic class. All other identifier types
  remain unsupported.

## DECIMAL

- Ukrainian comma separator; period decimals and scientific notation deferred.
- Existing integer domain and attached signs; 1–6 fractional digits.
- Fraction width retained (1,1 differs from 1,10); zeros are not silently dropped.
- Formal default uses feminine number agreement, whole-word and denominator
  agreement and і/й. One alternative reads the integer, кома, and each digit.
- The formal reading is nominative only; contextual declension and units deferred.
- Candidate costs: formal 0, comma reading 1. No learned probabilities.

Reference for formal decimal reading: Ukrainian language textbook, grade 11,
O. Avramenko, topic "Складні випадки узгодження й відмінювання числівників":
https://vseosvita.ua/lesson/11-morfolohichna-norma-chyslivnik-skladni-vipadky-uzghodzhennia-i-vidminiuvannia-chyslivnykiv-836492.html
. Implementation selects the explicit conjunction reading policy.

## Class competition and known limits

CARDINAL, automatic DIGIT and DECIMAL domains are disjoint.
Whole valid grouped decimals cost 1; malformed numeric runs cost 1.5;
generic passthrough costs 100 per chunk. This guard is lexical, not a general
entity classifier. Ambiguous digit-only phone numbers, comma-delimited lists,
spaced dates, measurements and identifiers can still be misclassified.
No changes to the independent TEST dataset. Two previous passthrough expectations
(001 and 3,14) intentionally change with new class support. The validated
NEMO-04 branch remains the earlier baseline.

## Validation

Run `python scripts/run_tests.py` after syncing overlay.
Verify normalization CSV and candidate JSONL. Inspect class tags with
`python scripts/sentence_candidates.py 'Код 007 і 3,14.' --show-tags`.
See [NEMO-05C/D](NEMO-05CD.md) for ORDINAL and FRACTION.
