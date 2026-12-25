# M05B — All-class gap review and annotation decisions

Status: proposals awaiting approval; no runtime or dataset mutation.
Source: Archive12312313113.zip, revision ca0549d, balanced CAL.
Dataset SHA256:
68cdee6cb87016a9746e12e658bb00895396af1902775962edcf736cb56018ec

13/13 targeted tests, 1.646 s; 208 records / 104 families.
1779 historical rows screened including regression CSV; no exact
text or cross-split target surface collisions. 8 cross-split masked
skeleton warnings, 208 provisional annotations. 104 CAL records,
91 positive and 13 explicit locks. VAL has not been evaluated.

| Class | Rules | Hybrid | Raw candidate | Final candidate |
|---|---:|---:|---:|---:|
| CARDINAL | 0/7 | 6/7 | 7/7 | 7/7 |
| ORDINAL | 4/7 | 4/7 | 4/7 | 4/7 |
| DECIMAL | 5/7 | 5/7 | 6/7 | 6/7 |
| FRACTION | 4/7 | 4/7 | 7/7 | 7/7 |
| DIGIT | 1/7 | 7/7 | 7/7 | 7/7 |
| MONEY | 6/7 | 6/7 | 6/7 | 6/7 |
| MEASURE | 5/7 | 5/7 | 5/7 | 5/7 |
| DATE | 4/7 | 6/7 | 4/7 | 6/7 |
| TIME | 3/7 | 7/7 | 5/7 | 7/7 |
| DURATION | 5/7 | 7/7 | 5/7 | 7/7 |
| ABBREVIATION | 2/7 | 2/7 | 4/7 | 4/7 |
| LETTERS | 6/7 | 6/7 | 7/7 | 7/7 |
| SYMBOL | 6/7 | 6/7 | 7/7 | 7/7 |

Hybrid: 71/91 spans, 85/104 exact sentences; rules 51/91 and
65/104. 20 span errors = 11 missing final gold candidates + 9
available-candidate failures. One correct surface output still has
wrong class/boundary (Б.). No sentence regressions, no caller-lock
violations, no unrelated edits, one boundary-mismatched edit.
Six temporal realizations, 34 logical masked rows, not latency.
Preserve report and all existing gold; new versions only after review.

## Grouped policy decisions (proposed)

| ID | Decision | Recommended resolution | Related CAL IDs (prefix core-balanced-v01-) |
|---|---|---|---|
| B01 | Accepted alternatives | Treat normative і/й euphonic variants as equivalent where grammatical; add validated variants explicitly, not fuzzy replacement. Keep exact output metric. | decimal-02-2 |
| B02 | ORDINAL inference | Support contextual bare ordinal and declared English suffix morphology through independent semantic evidence and feature-conditioned ordinal realization; do not turn every noun-associated integer into an ordinal. | ordinal-03-1, ordinal-03-2, ordinal-04-1 |
| B03 | Quantity inflection | Reuse feature-conditioned number/unit realization for DECIMAL, MONEY, MEASURE; preserve precision, currency and unit identity. Start with explicit case evidence; defer unsupported forms. | decimal-03-1, money-03-2, measure-03-1, measure-03-2 |
| B04 | FRACTION ambiguity | Adjacent explicit fraction declarations and verified partitive syntax may select existing FRACTION candidates; bare slash shape or locale alone does not settle ambiguous cases. No denominator/value changes. | fraction-01-2, fraction-02-1, fraction-02-2 |
| B05 | Lexical coverage | Support sentence-initial capitalization of known graphic abbreviations with original source provenance. No general uppercase expansion. Resolve ambiguous known expansions with bounded closed-set contextual evidence; abstain on insufficient evidence. | abbreviation-01-1, abbreviation-01-2, abbreviation-02-1, abbreviation-02-2, abbreviation-04-1 |
| B06 | Letter vs initial | If a single letter is explicitly named at sentence end, the sentence dot is punctuation, not part of ABBREVIATION. Preserve genuine personal initials. Review output and boundary separately. | letters-01-2 |
| B07 | Grouping and textual dates | Reuse existing grouped CARDINAL candidates and extend feature-conditioned DATE realization to validated textual dates. Do not change value or locale. | cardinal-04-1, date-03-2 |
| B08 | Symbol names | Distinguish symbol mention/name from structural use; select supported lexical reading only with contextual evidence. Multiple valid names need linguistic review. | symbol-01-2 |
| B09 | Split design | Distinguish deliberate shared structural templates from inadvertent leakage; audit masked skeleton groups and document exceptions or revise pre-freeze with new version. Do not claim unseen-template generalization for shared templates. | eight groups below |

B01 is an annotation proposal, not a runtime improvement. B06 is a
class/boundary issue even though output is correct. B03/B07 extend
realization architecture; do not implement per-record string patches.
B02 changes classification scope: needs cross-class counterexamples.
B04/B05/B08 require ambiguity/negative controls and explicit abstention.
No validation use for selecting rules or thresholds.

## Cross-partition skeleton warnings

- "частка дорівнює <TARGET> ." — FRACTION.
- "у полі частки зафіксовано <TARGET> ." — FRACTION/MEASURE copy.
- "у полі коду зафіксовано <TARGET> ." — DIGIT copy.
- "зустріч призначено на <TARGET> ." — DATE/TIME contrast.
- "час: <TARGET> ." — TIME format declarations.
- "зараз <TARGET> ." — TIME context.
- "у полі часу зафіксовано <TARGET> ." — TIME copy.
- "у полі символу зафіксовано <TARGET> ." — SYMBOL copy.

Recommendation: retain deliberate format labels and copy controls
as explicitly shared-template strata, with no unseen-template claim.
For ordinary contextual cues (fraction predicate, event scheduling,
and "зараз"), review whether distinct construction families are
needed in a subsequent draft version. No full-corpus independence
claim; external exposure ledger still unavailable.

## Proposed implementation batches after review

1. M05B-NUM: grouped cardinal, FRACTION selection, bare and localized
   ORDINAL; evaluate semantic and class/boundary errors.
2. M05B-REAL: DECIMAL, MONEY, MEASURE, textual DATE realization;
   reuse feature contracts, guard value preservation.
3. M05B-LEX: abbreviation capitalization and closed-set lexical
   selection, LETTERS/punctuation and SYMBOL distinction.
4. M05D: grouped linguistic review of all 400 records, not merely
   failed rows; preserve v0.1 hashes, freeze reviewed version and
   candidate configuration before VAL.
5. M05E: fixed-policy evaluation on reviewed validation partitions.

The historical missing/conflicting requirement slices still need
methodology verification; these diagnostic failures are not a
complete inventory of remaining Standard Core obligations.

## Reproduce mechanical triage (no model run)

    python scripts/audit_balanced_failures.py
    python scripts/run_tests.py --target tests/test_balanced_failure_audit.py --output-dir outputs/core-m05b-review --cache-dir .cache/regression

Seven new targeted parameter cases. Local execution pending.
