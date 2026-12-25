# NEMO-05H — Standard Core traceability audit

Audit snapshot: extension `c267a79`, methodology Baseline v1.0 (2026-12-12),
all 13 class coverage matrices from the user-supplied methodology archive.
Runtime evidence: Archive(9).zip, 648/648 pytest, 455/455 recorded output
comparisons, 63/63 candidate expected-coverage checks; 26.562 s including setup.
Darwin arm64, Python 3.11.14, Pynini 2.1.7, NeMo 1.1.0.

See [CORE-COVERAGE.csv](../../CORE-COVERAGE.csv) for one row per source matrix slice.
ABB/LET/SYM retain source IDs; other IDs are local audit identifiers in source
order, not approved methodology identifiers. A reference to a test family
indicates relevant representative evidence, not that every listed representative
is individually tested. This is a source/implementation audit, not a fresh
execution of the methodology's examples, independent accuracy or certification.

## Status semantics

- R: representative functionality implemented; relevant graph and regression
  family exist. Not exhaustive coverage or linguistic validation.
- P: partial implementation, domain limits, missing policy or context.
- M: missing required positive behavior; passthrough is not implementation.
- C: identified conflict between current baseline behavior and methodology.
  These take precedence over missing features. Other P rows may also contain
  policy gaps. English output examples are recorded for traceability but
  Ukrainian verbalization is the current engine target; English input notation
  remains relevant. No denominator adjustment or numerical coverage claim.

| Class | R | P | M | C | Slices |
|---|---:|---:|---:|---:|---:|
| CARDINAL | 4 | 6 | 3 | 0 | 13 |
| ORDINAL | 4 | 4 | 6 | 0 | 14 |
| DECIMAL | 6 | 5 | 5 | 0 | 16 |
| FRACTION | 3 | 8 | 11 | 0 | 22 |
| DIGIT | 2 | 4 | 8 | 1 | 15 |
| MONEY | 0 | 7 | 2 | 1 | 10 |
| MEASURE | 0 | 8 | 3 | 1 | 12 |
| DATE | 0 | 9 | 6 | 0 | 15 |
| TIME | 2 | 6 | 4 | 1 | 13 |
| DURATION | 1 | 9 | 5 | 0 | 15 |
| ABBREVIATION | 6 | 8 | 0 | 0 | 14 |
| LETTERS | 4 | 8 | 6 | 0 | 18 |
| SYMBOL | 7 | 7 | 1 | 0 | 15 |
| Total | 39 | 89 | 60 | 4 | 192 |

## Priority findings

1. MONEY precision: the default graph maps `5,5 грн` to major/minor units
   although MONEY §5.1 specifies preservation by default, minor-unit scaling
   only under SIMPLIFY_VALUE for that precision. Existing test is a baseline
   regression, not methodology compliance. Excess fractional precision must
   remain exact; no rounding. Preserve prior configuration for reproducibility.
2. MEASURE separator candidate: existing `2,5 кг` emits comma-based compound
   candidate despite reading-policy quarantine. Candidate eligibility must be
   controlled independently of tropical weights.
3. DIGIT: `007` alone is insufficient evidence of DIGIT. Distinguish explicit
   sequence, leading-zero quantity and deferred identifier contexts. Preserve
   unresolved behavior explicitly; do not relabel as PLAIN.
4. TIME/DURATION: fixed classification for colon notation cannot express
   HM/MS or TIME/DURATION alternatives. This requires a class/span hypothesis
   interface, not additional unconditional regex-like rules.
5. Existing tags carry raw or spoken values but no canonical offsets, semantic
   components, locale/profile or reading mode. Do not report span F1 or
   policy-filtered oracle accuracy before those interfaces exist.
6. Lexical entries and morphological alternatives require independent linguistic
   review. Unknown unchanged text is not necessarily PLAIN. Cost 0 is not gold.

## Next development batches

| Task | Deliverable | Acceptance gate |
|---|---|---|
| NEMO-05I-01 | Shared policy metadata and strict vs legacy profiles; MONEY precision and MEASURE quarantine | Exact value/precision; old snapshot reproducible; explicit mode eligibility |
| NEMO-05I-02 | Shared fraction and digit primitives | Mixed/vulgar/typographic fractions, grouped DIGIT with zero preservation; explicit domains |
| NEMO-05I-03 | Shared scales and ranges | Preserve scale/structure; optional exact expansion; no rounding; cross-class composition |
| NEMO-05I-04 | Quantity lexicons and composite grammars | MONEY/MEASURE/DURATION representative missing families and agreement |
| NEMO-05I-05 | Temporal and input-locale formats | DMY/MDY/YMD, partial dates, periods, clock formats, positional duration; unresolved ambiguity explicit |
| NEMO-05I-06 | Lexical coverage and source review | ABB/LET/SYM gaps, punctuation boundaries, reading mode provenance |
| NEMO-06 | Context-dependent span/class hypotheses and candidate ranking | Explicit selection interfaces and separate oracle/ranker metrics |
| NEMO-07 | Common independent evaluation | Frozen TEST; Core vs extensions vs robustness; no TEST-driven tuning |

Order is an engineering proposal, not an amendment to the methodology.
Implement one batch with positive, negative, contrastive and policy tests
before proceeding. Grammar factories remain Pynini/OpenFst relations.
Do not use independent TEST to develop or modify regression expectations.
No executable changes in this audit commit.
