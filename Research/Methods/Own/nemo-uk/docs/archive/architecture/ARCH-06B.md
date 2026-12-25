# ARCH-06B — Morphology policy audit and contextual DEV design

Status: initial audit complete; annotation review and fresh DEV pending.
Parent 27d2976, Archive123.zip. 19/19 targeted tests (1.149 s).
208/208 output parity and 156/156 contextual decision parity against
original LM-16 d20f3e0. No runtime or grammar change in this task.

## Observed results (52 previously inspected DEV sentences)

| Policy | Correct spans /48 | Exact sentences /52 | Selected /48 | KEEP /4 | Retained candidates | Masked rows |
|---|---:|---:|---:|---:|---:|---:|
| none | 39 | 43 | 43 | 4 | 190 | 1886 |
| hard | 40 | 44 | 43 | 4 | 75 | 424 |
| soft 1 | 39 | 43 | 43 | 4 | 190 | 1886 |
| soft 2 | 39 | 43 | 43 | 4 | 190 | 1886 |
| soft 4 | 41 | 45 | 43 | 4 | 190 | 1886 |

Pre-filter candidate recall 47/48 in all modes; this does not
measure candidate recall after filtering. Hard saves 77.52% of
logical masked rows; soft 4 uses 4.45x the hard workload.
Shared cache across policies: no independent latency measurement.
Soft 1/2 match none on every output. Soft 4 fixes three PLL
errors, introduces one error, and recovers one hard-filter error.
Do not select a penalty or calibrate margins on these 52 cases.

## Changed decisions

| ID | None | Hard | Soft 4 | Diagnosis |
|---|---|---|---|---|
| morph-nom-6 | correct | wrong | wrong | numeral Gen predicted instead of Nom; soft penalty crosses PLL gap 3.924133 |
| morph-dat-3 | correct | wrong | correct | numeral Nom/Masc instead of Dat/Fem |
| morph-ins-3 | wrong | correct | correct | instrumental form recovered |
| morph-ins-4 | wrong | correct | correct | instrumental form recovered |
| morph-loc-2 | wrong | correct | correct | locative form recovered |

morph-nom-6: soft 4 adjusted gap 0.075867; correct candidate
retained but outranked. This is not evidence for choosing a new
penalty between 2 and 4. Avoid per-example threshold tuning.

## Remaining failures under soft 4

- morph-nom-6: У каталозі 25 позицій. Existing accepted reading
  nominative; parser predicts genitive. Preserve old gold.
- morph-dat-2: Допомогли 3 родинам. DIGIT selected, semantic
  gap 0.07737; no morphology ranker invoked. Proposed correct
  class CARDINAL and reading трьом. Review semantic decision
  calibration separately from morphological policy.
- morph-gen-4: Після 12 місяців проєкт завершили. Gold span 12,
  actual primary span 12 місяців, output Після дванадцять місяців
  проєкт завершили. Proposed review as complete DURATION span
  under existing minimal structurally complete unit policy,
  target дванадцяти місяців. Boundary correction alone would
  not fix inflection. Requires separate DURATION coverage task.
- lm-hm-2 / lm-ms-2 / lm-ms-3 / lm-hm-3: Поїздка тривала 2:30.;
  Пісня тривала 2:30.; Трек триває 3:15.; Переліт тривав 5:20.
  All deliberately abstained via duration_without_verified_mode.
  Prior annotations assume HM/MS. Proposed review distinction:
  explicitly declared format -> required normalization;
  pragmatically likely but not specified -> context-dependent
  interpretation or KEEP under conservative policy. Need annotation
  decision before changing metrics. Do not retroactively rewrite
  archived DEV or treat abstention as confirmed correct.

## Proposed fresh contextual DEV (not TEST, not yet generated)

Versioned 144 records, family-disjoint calibration and validation,
with disjoint numeric surface sets where feasible. Counted nouns,
context templates, and numeric surface allocation checked against
historical DEV and v0.2 TRAIN. Distinct forms and naturally written
contexts; no copied sentence templates or generated surface-only
variants across splits. Human review before policy comparison.

| Group | Count | Coverage |
|---|---:|---|
| CARDINAL case / gender / animacy | 72 | 12 per case, include governed Gen nouns, 1/2/3/4, compound endings, animate accusative |
| Semantic CARDINAL vs DIGIT | 24 | same surface in quantity, code, and genuinely underdetermined contexts |
| DURATION and TIME | 24 | explicit ordered units, context-only clues, and underdetermined colon forms |
| Compound DURATION vs CARDINAL boundary | 12 | different syntactic contexts with written time units |
| Multi-span and preservation | 12 | independent ambiguous targets, unsupported forms, untouched ordinary text |

Proposed 72 calibration / 72 validation, balanced by group.
Assign whole families, not individual records. Counts are a
design proposal and may be revised before dataset creation.
Use existing project span/target/locale conventions, accepted
alternatives and optional morphology features. Include family ID,
source and review status. KEEP is an action, not a semiotic class.
Use an explicit policy label for underdetermined cases; preserve
the distinction between lexical invalidity and ambiguity.
Keep raw text, no error correction. Do not assume an accepted
variant is the only valid reading. Independent TEST untouched.

## Evaluation gate

Freeze reviewed annotations and split manifest before running
comparisons. Compare existing none/hard/soft fixed policies first;
any calibration performed only on calibration partition, frozen
before validation. Report per-class and per-case counts, raw
boundary/class recall, pre- and post-filter candidate recall,
coverage, selective accuracy, exact sentence success, KEEP and
extra edits, logical workload. Compare independent warm timings
only after policy is selected; no generalization claim until TEST.
Maintain hard default until fresh evidence supports a change.

## Next actions

1. Review proposed annotation decisions above (especially duration
   ambiguity and complete compound span). Preserve archived scores.
2. Create and review fresh contextual DEV with recorded exposure
   checks against prior training/development sources.
3. Evaluate fixed policies; consider calibrated semantic margin
   and morphology evidence only with reviewed data.
4. ARCH-07 multi-span inference and PROTECTED-01 validity handling
   remain separate tasks. No new neural architectures required.
