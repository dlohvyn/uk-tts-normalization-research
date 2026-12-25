# M05D — Standard Core DEV v0.2 release candidate

## Status and scope

User reports all corrected LEX regression tests passed at 71db8d6.
No new report archive for that revision was supplied; exact count,
parity and post-fix CAL measurements not independently rechecked.
The runtime and uk grammar tree are pinned unchanged. This is a
review/freeze batch, not additional implementation optimization.

AI-assisted source review of the 144 contextual, 48 protection and
208 balanced records. 400 source sentences unchanged (200 CAL,
200 VAL), 419 targets (349 NORMALIZE, 48 KEEP, 22 DEFER).
12 records changed in v0.2; 388 retained. Original v0.1 files and
historical reports remain immutable. Stable IDs and original policy
IDs retained for traceability/backward schema validation. Version
and strict review decisions are governed by the release manifest.
No validation inference occurred during review.

## Grouped reading policy and linguistic decisions

| Group | Resolution |
|---|---|
| CARDINAL | Preserve source value, grammatical case and agreement. Remove unverified сімма variants in the balanced instrumental example; retain сімома variants. Compound animate accusative evaluated jointly with unchanged noun. |
| ORDINAL | Keep contextual bare, suffixed and Roman readings; English suffix only under declared input locale. Preserve the suffix-compatible grammatical interpretation. |
| DECIMAL | Keep written precision, no value simplification. Explicitly add valid й in 1,6 and formal і in 19,75. No fuzzy і/й substitution metric. |
| FRACTION | Preserve numerator/denominator and mixed structure, including zero/equal fractions; invalid denominator KEEP, ambiguous slash DEFER. |
| DIGIT | Preserve digit sequence/zeros, contextual numeric identifiers as DIGIT; explicit-copy protection wins. |
| MONEY | Preserve explicit currency identity: USD reference retains доларів США, not generic доларів. Keep full коп. in terminal compound boundary, retain dual-use sentence dot in reconstructed output. |
| MEASURE | Preserve unit identity, integer/fraction agreement and source precision; unsupported technical units DEFER. |
| DATE | Preserve valid calendar fields, declared locale, grammatical day context. Invalid calendar values KEEP, no repair. |
| TIME | Strict preserves explicit zero minute field; 12:00 and 20:00 references include нуль хвилин. Omission is a separate simplification policy, not strict. |
| DURATION | Full written amount+unit boundaries, HM/MS only with sufficiently explicit evidence; ambiguous mode DEFER under conservative policy. |
| ABBREVIATION | Sentence-initial expansions preserve capitalization (four records); retain exact lexical expansions and complete graphic units. |
| LETTERS | Preserve genuine personal initials, separate terminal sentence dot for named letters; explicit spelling vs READ_AS_WORD as existing reference. |
| SYMBOL | Retain conventional registered names in explicit mention contexts; avoid classifying punctuation/structural unit components as standalone symbols. |
| Protection and mixed | KEEP for explicit locks/opaque written forms/invalid values; DEFER for underdetermined/unsupported values. Distinguish source metadata from automatic inference. Preserve original offsets and unaffected text. |

These decisions are proposed review conclusions under the already
selected strict research scope. No new universal reading policy or
exhaustive linguistic alternative list is asserted. The precise
before/after targets and sentence references are in
data/core-dev-v02-review.json. Remaining ambiguity outside the
finite accepted set is a documented evaluation limitation.

## Exposure and split policy

No source sentence changes, no new generated text. Whole-combined
review identifies 11 shared masked skeleton groups and two shared
target surfaces. Retain them as deliberate shared structural/copy
template strata; partitions are record-disjoint, not construction-
or vocabulary-disjoint. No unseen-template generalization claim.
Re-run exact screening against tracked historical data, both
generators, regression CSV, optional external historical files.
External ledger unavailable, no full exposure certification.
Do not test reserved independent TEST material here.

## Frozen protocol

- Candidate files data/*-v02.jsonl (three), review JSON, local audit.
- Runtime base 71db8d6, strict, rules and hybrid_hard_lex only.
- Preserve all default settings. Lex preset includes structural
  protection, integer evidence, agreement, temporal realization,
  composition, numeric context, quantity realization and lexical context.
- Manifest binds dataset SHA256, source revision, runtime/grammar
  tree hashes, installed overlay identity, semantic-head bytes and
  training hash, model revision, device request and package versions.
  Model/parser actual metadata additionally reported at inference.
  This is not a full weight-file/environment bitwise attestation.
- The candidate rows remain explicitly provisional in immutable files.
  Explicit local author authorization creates a freeze manifest and
  permits fixed validation; this is separate from independent human
  certification. Report source provisional flag plus authorization.
- No tuning after VAL. Report paired CAL/VAL separately; v0.1 metrics
  not directly comparable to v0.2 corrected gold. M06 independent
  TEST design and method/latency comparison remain separate.

## One local batch

    python scripts/run_tests.py --target tests/test_core_dev_freeze.py --target tests/test_core_dev_evaluation.py --target tests/test_balanced_dev.py --target tests/test_lexical_context.py --output-dir outputs/core-m05d --cache-dir .cache/regression
    python scripts/freeze_core_dev.py --regression-csv outputs/core-m05-full/normalization-results.csv --approve-reviewed-candidate
    python scripts/evaluate_core_dev.py --dataset all --split calibration --config rules --config hybrid_hard_lex --cache-dir .cache/regression --release-manifest outputs/core-dev-v02-freeze.json --output outputs/core-dev-v02-calibration.json
    python scripts/evaluate_core_dev.py --dataset all --split validation --config rules --config hybrid_hard_lex --cache-dir .cache/regression --release-manifest outputs/core-dev-v02-freeze.json --output outputs/core-dev-v02-validation.json

Run only after reviewing the change ledger. Omit approval flag
and use a separate --output path for an audit-only candidate
manifest if desired. Validation gate rejects unauthorized or
changed identity. Do not overwrite evaluation reports. Local
execution pending; no independent TEST or validation claims.
