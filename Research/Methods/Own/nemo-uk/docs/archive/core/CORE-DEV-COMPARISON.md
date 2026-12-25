# M06B-01a — Common DEV calibration comparison

TEST remains deferred; no reserve inputs accessed. Fixed v0.2 data
hashes, 200 calibration records, 15 caller-lock records excluded
from the common no-lock track, leaving 185. VAL untouched.
Prior M05 protected-metadata results are a different track.

Prepare inputs (id, text, format_locale) and separate references.
Predict reads inputs only. B0 identity, B2 strict deterministic
routed WFST, B3 existing Rules with structural protection,
H1 frozen hybrid_hard_lex settings. B1/N1 remain absent until
external adapters and method provenance supplied; never substitute.
Runtime identity check reuses M05 runtime base and installed tree
verification. Records current environment and semantic head hash;
does not claim the old frozen manifest identity is identical.
No model fitting, grammar changes or TEST release.

Run from nemo-uk:

    python tests/test_core_dev_comparison.py
    python scripts/compare_core_dev.py prepare
    python scripts/compare_core_dev.py predict --method B0
    python scripts/compare_core_dev.py predict --method B2 --cache-dir .cache/strict
    python scripts/compare_core_dev.py score

Then B3 and H1 with the same input bundle/cache directory and
known saved semantic head; record device. Use existing cache path
if different. Predict refuses overwrite; score creates sequential
immutable reports. External adapters must provide ordered id/output
JSONL and tn-dev-method-run-1 metadata (scope, method, inputs_sha256,
predictions_sha256, records, identity, config). No external execution
in this step. No arbitrary dataset path accepted.

Metrics: exact against whole accepted references; minimum raw
Levenshtein distance independently for word and character units,
ties longer reference then lexical; sum edits / sum selected
reference lengths. WER whitespace, CER code points, no casefold
or punctuation stripping. Report paired exact improvements/regressions.
No span metric for text-only common comparison; native metrics and
runtime benchmark separate. Explicitly descriptive DEV only.
Six synthetic contract tests added; local execution pending.

## M06B-01a — researcher-reported results

185 calibration sentences: 183 uk-UA, 1 en-GB, 1 en-US.
15 caller-lock sentences excluded as predeclared. B0 and B2
prediction and scoring completed; unit-test count not reported.

| Method | Exact sentence | WER edits/reference tokens | CER edits/reference code points |
|---|---:|---:|---:|
| B0 | 16/185 (8.65%) | 502/1126 (44.58%) | 3250/8028 (40.48%) |
| B2 | 95/185 (51.35%) | 191/1136 (16.81%) | 731/8081 (9.05%) |

Paired B0->B2: 90 improvements, 11 regressions, 84 unchanged
correctness (5 both correct, 79 both incorrect). Net +79 correct,
+42.70 percentage points. Reference denominators differ because
whole accepted reference selection is per prediction under the
predeclared edit-distance policy. No span or timing inference.
Regression causes not yet inspected. Descriptive CAL evidence only.

## M06B-01b — existing contextual methods

Reuse identical input/reference bundle, do not prepare again. Run
B3 and H1 with existing cache, semantic head and device settings;
score writes next immutable comparison snapshot.

    python scripts/compare_core_dev.py predict --method B3 --cache-dir .cache/strict
    python scripts/compare_core_dev.py predict --method H1 --cache-dir .cache/strict
    python scripts/compare_core_dev.py score

No config changes, no TEST or VAL execution. B1/N1 remain pending.
Check B2/B3/H1 run metadata for matching runtime/grammar/head
identities and environment (document-only revision changes allowed).
Do not directly compare protected-metadata M05 results to this
no-caller-lock 185-record track. No target quality threshold assumed.

## M06B-01b — researcher-reported internal comparison

All four methods scored 185 CAL no-lock records.
B3 exact 78/185; WER 236/1136; CER 1461/8081.
H1 exact 180/185; WER 7/1136; CER 37/8081.
B0->H1 +164/-0, B2->H1 +87/-2, B3->H1 +102/-0.
B2->B3 +15/-32. B3 is more conservative relative to B0,
but has lower overall exact accuracy than B2. Causes not inspected.
Descriptive CAL only, no independent generalization claim.

## M06B-02 — independent rule-based adapter

Pin dissertation-research revision 5c440b896050c1d8c5ff24cdd0d162d2636644dd,
code/rule_based_tn v0.6.0. Default core_normalizer candidate profile,
preserve_terminal, en-GB Latin names, READ_SYMBOL, input locale per
record, no optional morphology or external locks. All 13 classes
represented, partial format coverage; separate implementation, not an
independently certified baseline. Standard library runtime, package
declares Python >=3.13. Extract only pinned package .py/.json regular
files via git archive into temporary directory. Do not change
external repository, checkout, rules, or frozen references.
Record per-file SHA256, revision, config and environment.

    python tests/test_core_dev_rule_based_adapter.py
    python scripts/compare_rule_based_dev.py --dissertation-root /Volumes/External/research/audio-research
    python scripts/compare_core_dev.py score

Expected 5 synthetic tests, 185 B1 predictions, only N1 pending.
Local execution pending. No neural comparison or performance claims yet.

## M06B-02 local import correction

Researcher reports 5/5 adapter tests passed; prediction failed at
package origin guard before inference. Likely macOS /var vs
/private/var canonical path mismatch: prior guard resolved only
module origin. Canonicalize temporary root and verify exact resolved
rule_based/__init__.py identity, not merely containment. Add two
synthetic origin tests (symlink alias accepted, foreign/missing
origin rejected). Seven tests expected; local retry pending.
Existing B0/B2/B3/H1 outputs unchanged, B1 still absent.

## B1 local retry succeeded

185 predictions at pinned 5c440b8, exact 107/185 (57.84%),
WER 174/1129 (15.41%), CER 888/8067 (11.01%). B0->B1 +96/-5;
B2->B1 +29/-17; B1->H1 +73/-0. B1 highest deterministic exact
and WER; B2 lower CER. All CAL only. Retry test count not reported.
N1 remains unavailable as full Core checkpoint; see CORE-DEV-ABLATION.md.
