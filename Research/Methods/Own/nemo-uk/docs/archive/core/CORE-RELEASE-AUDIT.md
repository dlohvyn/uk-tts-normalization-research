# M05A — Standard Core release coverage audit

## Verified M04A checkpoint

Archive12312313.zip, revision 77ace2d: 99/99 tests, 2.659 s;
LM-16 parity pass. Both composition records have correct complete
DURATION boundaries. All 96 outputs identical to M03C. Span success
76/83, sentence success 89/96, raw boundary recall 81/83, effective
boundary recall 83/83, final candidate recall 82/83, raw candidate
recall 74/83. No extra or unrelated edits, KEEP/DEFER 22/22,
no caller-lock violation (2 locks), 190 logical masked rows.
No independent TEST or inference-latency claim.

Freeze hybrid_hard_composition as the experimental comparison candidate,
not a new default. No further calibration-specific rules. M04B general
joint boundary decoding is deferred as a research extension; current
nonoverlapping original-source edits and limited composition are the
implemented scope, not evidence of arbitrary joint search.

## Historical coverage matrix

192 slices, 39 R / 141 P / 10 M / 2 C (historical labels, not current
release readiness). All 13 classes have implemented grammar relations.
The existing matrix predates M03/M04. Keep it unchanged pending
methodology review. audit_core_coverage.py resolves regression references
against current JUnit, flags missing/ambiguous/nonpassing references,
and aggregates actual contextual DEV results by class. A passed
reference is traceability only, not a proof of complete coverage.

| Class | Historical R/P/M/C | Calibration correct/normalizable |
|---|---|---|
| CARDINAL | 4/9/0/0 | 48/53 |
| ORDINAL | 4/9/1/0 | none |
| DECIMAL | 6/8/2/0 | none |
| FRACTION | 3/17/2/0 | 0/1 |
| DIGIT | 2/12/0/1 | 6/6 |
| MONEY | 0/10/0/0 | none |
| MEASURE | 0/12/0/0 | 2/2 |
| DATE | 0/15/0/0 | 4/4 |
| TIME | 2/9/1/1 | 5/6 |
| DURATION | 1/13/1/0 | 11/11 |
| ABBREVIATION | 6/8/0/0 | none |
| LETTERS | 4/12/2/0 | none |
| SYMBOL | 7/7/1/0 | none |

Only seven classes have positive normalization targets in this
contextual calibration. No contextual accuracy estimate for ORDINAL,
DECIMAL, MONEY, ABBREVIATION, LETTERS or SYMBOL.

## Review priorities (proposed, not approved scope changes)

- M05B1: check DECIMAL-09, ORDINAL-10, FRACTION-13, SYM-09 against
  normative case/variant requirements. Prioritize obligatory forms,
  do not confuse optional alternative enumeration with correctness.
- M05B2: DIGIT-14 and TIME-11 historical conflict statuses now have
  opt-in contextual evidence. Reassess using reviewed data; no
  automatic promotion to R. Resolve slash ambiguity with explicit
  locale/context rather than a blanket FRACTION rule.
- M05B3: DECIMAL-16 and FRACTION-15 contain English reading scope
  issues. English output is excluded; English input-format support
  must still be assessed separately.
- M05B4: TIME-08, DURATION-09 natural readings; explicit zero-minute
  omission is a policy question. Strict profile preserves zero.
  Review permitted simplification rather than change gold post hoc.
- M05B5: LET-11, LET-15: clarify Core lexical spans vs Extension
  composite identifier verbalization; distinguish structural
  protection from literal copy. Review contextual lexical ambiguity.
- M05C: prepare a new balanced contextual DEV supplement targeting
  the six absent classes plus FRACTION and MEASURE. Proposed
  8 contrast families per class, two examples per family (128 total,
  64 CAL/64 VAL). Families disjoint by construction; exact and
  near-duplicate exposure screening before approval. Do not use
  existing regression sentences as fresh examples or tune on VAL.
  Quotas provisional; consult actual class specifications before
  writing examples. No new dataset generated here.
- M05D: grouped linguistic review of current 192 records and new
  supplement; freeze approved gold and manifest. Keep earlier hashes
  and historical results. Only then evaluate frozen validation.
- M06: independent TEST from separate reserved corpus, comparable
  rule-based/WFST/hybrid/neural protocols and performance ablations.
  No independent TEST generation or access in M05A.

## Local evidence gate

Run full regression, not only recent targeted tests. Existing baseline
reference and M04A calibration report are retained unchanged.

    python scripts/run_tests.py --output-dir outputs/core-m05-full --cache-dir .cache/regression
    python scripts/audit_core_coverage.py --junit outputs/core-m05-full/test-report.xml --dev-report outputs/core-dev-composition.json

Return core-m05-full/ and outputs/core-coverage-audit.json.
The audit accepts historical M04A DEV report intentionally; full test
report identifies current revision. No exact expected test count
until full collection. No runtime, grammar, model, gold or default
changes. Local verification pending.


## M05A verified / revised M05C

Full regression 1685/1685, 181 referenced slices pass, 9 without
references, 2 ambiguous ordinal references now qualified.
Supersede the earlier 128-record proposal: 208 new records,
16 per class, 104/104 CAL/VAL. See CORE-BALANCED-DEV.md.
