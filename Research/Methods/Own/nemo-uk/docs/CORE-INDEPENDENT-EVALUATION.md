# M06 — Independent comparative evaluation protocol (proposal)

Status: design for approval, not an executed independent experiment.
Fixed candidate: hybrid_hard_lex at runtime base 71db8d6.
M05 frozen reports are descriptive DEV evidence only.
Do not modify runtime, grammar, model or frozen DEV annotations
based on VAL outcomes. A future revised method requires a new
development version and a new untouched evaluation set.

## M06A — Independent TEST design and custody

Prefer the separate dissertation-wide standards-driven TEST dataset,
not a NeMo-specific gold set. No access to independent TEST contents
or reserved corpus in this repository was established for this task.
Do not reuse DEV/VAL, regression fixtures, generated context heads,
training examples or the same template families.

Proposed initial target (subject to available corpus and approval):
650 positive targets, minimum 50 per Core class, plus 150 preservation/
ambiguity/negative-control records. Each class stratified by basic
format, morphology/context and supported composite/localized cases.
Use standards-driven coverage and separately sampled natural-text
records; if natural text is available, report that stratum separately,
not as a representative population claim. The exact number of records
may differ from target count due to multiple spans. Avoid filling
quotas with near-identical templates. Freeze quotas, sampling method,
annotation policies and exclusions before running any TEST inference.
Retain independent provenance, locale, span offsets, class, mode,
accepted readings, explicit caller lock metadata and source/cluster
IDs. Document unsupported scope and annotator disagreements.

Exposure audit: exact NFC/casefold/whitespace key, normalized template
skeletons, near-duplicate checks, source-document and generation-family
disjointness across TRAIN/DEV/VAL/TEST, with external exposure ledger.
Shared ordinary values alone are not automatically leakage; report
overlap and distinguish shape/value from full context/template.
No model-prediction-driven annotation changes. Prefer independent
human linguistic review before sealing gold. TEST custodian should
hold references separately from inference inputs; use output-only
prediction artifacts then score. If no reserved corpus or exposure
ledger exists, explicitly describe reduced independence and do not
claim full leakage exclusion.

## M06B — Comparative methods

Freeze exact method versions, settings, dependencies and artifacts
before exposing TEST. Candidate comparison tracks:

| ID | Method | Required inputs |
|---|---|---|
| B0 | Identity/no normalization | Source sentence |
| B1 | Independent regex/rule-based baseline | Same source and locale; pin existing implementation |
| B2 | Deterministic routed WFST | Same source and locale; pin strict profile |
| B3 | Conservative WFST contextual Rules | Existing rules configuration |
| H1 | Contextual hybrid (frozen) | hybrid_hard_lex |
| N1 | Neural TN baseline | Separate neural repo; freeze checkpoint/training data before TEST |

B1 and N1 are external implementation dependencies, not assumed
available. Record any absent method rather than substitute B3 under
the same label. Compare exact sentence and common text metrics on
identical sentences and locale metadata. Explicit caller locks:
separate metadata-aware track (only methods that support the same
locks) and no-lock track (same unprotected input for all methods).
Never silently mask input for a subset of methods. Deterministic
routed and sentence-to-sentence baselines cannot report native span
classification/selection metrics without a declared compatible
alignment protocol; report N/A rather than fabricated results.
No gold class/offsets in end-to-end inference.

Report positive span success (exact offsets + class/mode + accepted
reading), sentence exact match (against accepted outputs), class
micro/macro rates and denominator, raw/final candidate recall,
selection coverage/accuracy, preservation, unrelated and boundary
edits where supported. Report paired method differences and
improvement/regression counts. Separate class-balanced and natural
strata. If enough independent source families exist, use a
predeclared paired cluster bootstrap over source families for
uncertainty intervals; avoid treating sibling template records as
independent observations. No inferential claim from tiny strata.

## M06C — Runtime/performance and ablation

Use common device, versions, input order and fixed concurrency.
Measure cold start/graph preparation/model load separately from
warm normalization, repeat runs with randomized but seeded order,
synchronize accelerator timings where necessary, report median/p95
latency and throughput, peak memory with measurement procedure.
Logical MLM masked rows and parse counts are separate workload
metrics. Include unique/unseen surfaces and repeated-surface
conditions; record caches and reset procedure. No compilation time
as inference latency. Record hardware and actual device.

Ablation ladder (predeclare; no hyperparameter search on TEST):
rules, hybrid_none, hybrid_hard, hybrid_hard_evidence,
hybrid_hard_agreement, hybrid_hard_temporal,
hybrid_hard_composition, hybrid_hard_numeric,
hybrid_hard_real, hybrid_hard_lex. This cumulative ladder measures
incremental effects in one order, not independent causal contributions.
If required, predefine one-module-off ablations subject to compatible
dependencies; do not pick ablations from TEST results. Report all
predeclared outcomes. Run harness smoke checks on DEV only, then
lock code/config and execute TEST once under the fixed protocol.

## Next execution gate

1. Obtain the dissertation-wide independent TEST specification,
   reserved source inventory (not prediction labels), exposure
   ledger and schema; confirm class quotas and custody.
2. Build versioned common interchange schema/adapters on DEV.
3. Freeze comparison methods, experiment manifest and metric
   implementation; dry-run only on known DEV.
4. Run sealed TEST protocol and record immutable raw predictions,
   scores, environment and analysis.
5. Standard Extension and further method optimization only in
   separately versioned development work.

This proposal does not generate TEST examples, certify a reserved
corpus, run inference, or change the M05 frozen implementation.
