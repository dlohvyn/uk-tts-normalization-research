# Standard Core research roadmap

Working branch feature/nemo-core-m01-m02; parent d7f2ab0.
Grouped milestones; avoid per-example approval loops.
Baseline: ARCH-05 validated packaged runtime, ARCH-06A validated
none/hard/soft policies, original LM-16 reference d20f3e0.
Hard default remains unchanged; no independent TEST tuning.

| Milestone | Tasks | Acceptance gate | Status |
|---|---|---|---|
| M01 Dataset foundation | Core DIGIT mapping, 144 contextual + 48 protection, integrity and linguistic/exposure review | approved annotations, versioned hashes, review ledger | Draft ready; review pending |
| M02 Protection/validity | caller locks, opaque detection, validity reason taxonomy | zero caller-lock violations; automatic protection and controls separately | First implementation; tests pending |
| M03 Contextual quality | semantic calibration, morphology policies, DURATION and ORDINAL context, Core readings | reviewed calibration; frozen validation results | Pending |
| M04 Multi-span | original-source span orchestration, overlap, contextual dependencies, budget | exact reconstruction and mixed-sentence tests | Pending |
| M05 Core completion | audit CORE-COVERAGE.csv for all 13 classes, fill mandatory gaps, integrate TTS frontend | full regression, coverage matrix, limitations | Pending |
| M06 Evaluation | independent TEST, rule-based/WFST/hybrid/neural comparisons, ablations, cold/warm performance | reproducible evaluation | Pending |
| M07 Extension | IDENTIFIER/ELECTRONIC/TELEPHONE/ADDRESS and composite reading | separate profile, specs and datasets | Deferred |

## M01 batch

- data/core-context-dev-v01.jsonl: 144 provisional manual synthetic
  records, {"calibration":72,"validation":72}, groups {"cardinal_morphology":72,"cardinal_digit":24,"temporal_ambiguity":24,"compound_boundary":12,"multiple_spans":12}.
  Actions {"NORMALIZE":134,"DEFER":18,"KEEP":4}. Six morphology cases, six per case
  per partition. Morphology reference features are not inference inputs.
- data/protection-context-dev-v01.jsonl: existing 48 records.
- scripts/validate_core_dev.py audits both against tracked historical DEV
  plus generated v0.1/v0.2; optional external historical JSONL.
- Authoring exact canonical text check against 114 tracked
  historical rows (includes repeated records across sources): no duplicate.
  Cross-split exact target surface overlap: [].
  Declared family isolation is not proof of semantic novelty; related
  constructions and numeric patterns can recur. External exposure
  screening, near-duplicate audit and linguistic approval pending.
- Conservative DEFER for unverified duration format is provisional.
  Complete DURATION spans and all inflected variants require review.
  Do not modify historical LM-15 gold or tune on validation.

## M02 batch

- ProtectedSpan original-source [start,end) caller locks; opt-in narrow
  URL/email/version/file and labelled mixed-ID detector.
- Contextual selection wrapper blocks intersecting primary decisions
  before neural providers; independent reconstruction verifies edits.
  No placeholders. Unrelated spans remain eligible unless part of the
  same primary span. No automatic digit-only lock.
- Contextual rules and hybrid modes supported. deterministic_routed
  lacks edit provenance; rejects explicit locks and auto protection
  rather than silently using another baseline.
- Existing guards unchanged. Reason-aware validity, context copy
  requests, full external fallback enforcement and general overlap
  resolution remain pending. Local providers see original context;
  no remote fallback is enabled by this implementation.
- No grammar/FAR changes. Detector narrow, not complete Extension.

## Local verification

    uv pip install -e ./runtime --no-deps
    python scripts/validate_core_dev.py
    python scripts/audit_structural_protection.py
    python scripts/run_tests.py --target tests/test_runtime_protection.py --target tests/test_runtime_policies.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m01-m02 --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m01-m02.json
    uk-tn --mode rules --structural-protection --json --cache-dir .cache/regression "Артикул AX-704 має 8 варіантів."

Expected 31 targeted tests (12 protection + 19 prior). Original LM-16
parity gate with protection disabled. Do not regenerate reference.
Report both audits, tests and parity together. Local verification pending.

## Next batch

M01 linguistic review and near-duplicate/exposure check, explicit
approval of duration ambiguity, compound boundaries and alternate
readings. Freeze reviewed annotations only after review. M02 evaluate
automatic detection separately from caller locks, exact-copy, false
protection, normalizable span success and overlapping edits. Do not
pass gold to automatic recognition. M03 evaluate fixed policies on
reviewed DEV; calibrate only on calibration partition. Systematic
failure families, not example-specific patches.


## Draft review pass

Five records revised during source review: incompatible animate
accusative alternatives removed where the written noun requires
genitive morphology; one time preposition corrected; one PIN label
rephrased to avoid an extra unannotated lexical target. This is not
final linguistic approval. Structural detector audit separates
exact boundaries, unmatched detections and overlaps with positive
normalization targets. Explicit metadata is validated separately;
numeric-only copy requests and invalid-value guards are outside the
automatic opaque detector's scope. No runtime copy accuracy claimed.


## M01/M02 verification checkpoint — 6bc860d

Archive43121.zip: 31/31 targeted tests, 1.257 s. Baseline parity
208/208 output, 156/156 contextual decisions against d20f3e0.
Structural audit 10/10 exact detection boundaries (8 protection,
2 contextual), 0/167 normalizable target overlaps; 4 explicit locks
validated, 2 numeric-only copy requests out of automatic detector
scope. This is a small provisional detector diagnostic, not runtime
protection accuracy. core-dev-audit.json absent; rerun integrity audit.

## M02/M03 batch — reviewed-policy diagnostics

New review ledger CORE-DEV-REVIEW.md. Annotations unchanged.
Runtime optional include_analysis=True exposes actual original-source
analysis for evaluation; no change to selection, grammar or defaults.
Default CLI/API still omits analysis (None). No new model training.
Evaluation checks actual runtime edits via independent reconstruction,
preservation by reason, explicit-lock violations, false protection,
extra edits, normalizable span success and conditional candidate
retention within chosen semantic group. Copy alone is not reason
accuracy. Calibration 96 records only by default; validation blocked
while provisional unless explicit diagnostic override. Fixed configs:
rules, hybrid_none, hybrid_hard, hybrid_soft4. Optional
hybrid_hard_no_auto isolates detector contribution while retaining
caller locks. Timing not controlled (shared providers/provenance).
No thresholds calibrated, no TEST changes.

    python scripts/validate_core_dev.py
    python scripts/run_tests.py --target tests/test_core_dev_evaluation.py --target tests/test_runtime_protection.py --target tests/test_runtime_policies.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m02-m03 --cache-dir .cache/regression
    python scripts/evaluate_core_dev.py --cache-dir .cache/regression

Expected 35 tests (4 new +31 previous); output
outputs/core-dev-calibration-evaluation.json. Missing integrity audit
must be resolved; if validator raises, return exact traceback, do not
silently discard exposed records. Next batch: assess calibration
failure families, agree grouped review decisions, repair only systematic
selection/grammar gaps, freeze reviewed validation before evaluation.


## Exact-exposure correction

Local validator rejected prot-v01-val-explicit_lock_time-control:
"Годинник показує 10:35." exactly matches v0.1 validation record
clock_now:10:35. Reconstructed both historical generators (334+210)
and 66 tracked records: 610 historical rows, one exact collision
among 192 draft records before correction. Replace the control with
"За місцевим часом зараз 10:35.", nominative TIME verbalization;
retain surface, contrast family, partition, action and record ID.
The prior draft is preserved by Git history. No historical generator
or archived evaluation data changed. Validator now reports all
exact-text conflicts in one fail-closed report before regular checks.
Exact comparison is not near-duplicate or corpus-wide exposure
screening; linguistic review remains pending. Rerun the local audit.


## M03 calibration checkpoint — 2bbacc6

Archivedev.zip: 35/35 tests in 2.036 s. Integrity audit passed:
48 protection and 144 contextual rows, 610 historical rows checked
for protection, 658 for contextual (including protection). No exact
text conflicts or exact target surface overlap within each dataset
across splits. All annotations provisional. Grammar fingerprint
70e2ba031e640e9c2afc. 96 calibration sentences, 83 normalizable,
11 KEEP, 11 DEFER. Validation not evaluated.

| Config | Spans /83 | Sentences /96 | KEEP /11 | DEFER /11 | Masked rows |
|---|---:|---:|---:|---:|---:|
| rules | 12 | 25 | 11 | 10 | 0 |
| none | 47 | 61 | 11 | 10 | 2712 |
| hard | 50 | 64 | 11 | 10 | 389 |
| soft4 | 50 | 64 | 11 | 10 | 2712 |

All configs 81/83 primary boundaries, 81/83 class/mode recall,
74/83 candidate recall, zero false protection, zero caller-lock
violations (2 locks). Hard conditional retention 45/47 vs 47/47
none/soft. Hard and soft equal aggregate quality, not identical
outputs. Hard saves 85.66% logical masked rows, not measured latency.
Hard: 24/36 morphology, 5/8 CARDINAL/DIGIT, 5/8 temporal,
2/6 compound, 6/9 multiple-span, 8/16 protection subset.
24 reachable errors: 13 semantic abstentions, 8 singleton,
2 PLL, 1 unchanged-rule-scope. Nine unavailable accepted candidates:
TIME inflection/whole hour policy (3), DATE inflection (2),
compound DURATION (4 including 2 boundary errors).
Two compound partial edits have correct sentence output but wrong
full-span boundary (cal-125/126); legacy extra-edit metric counts
them. New unrelated-edits metric separates actual out-of-target
edits. No changes to gold; animate accusative forms and other
linguistic questions require review.

## M03A — Integer semantic evidence experiment

Opt-in integer_evidence=True / --integer-evidence. Adjacent explicit
code/reference label -> DIGIT, narrow adjacent copy request -> KEEP;
when no label, exact NUM nummod/nummod:gov relation to immediately
following common counted noun -> CARDINAL. No proper/reference noun,
ordinal tag, cross-clause or unaligned token inference. Leading-zero
integer with supported label eligible for DIGIT; without verified
context abstains. Existing anchored rule, safety guard, candidate
group, budget and protection constraints remain in force. Reuse parse
cache for morphology. Fallible heuristics: not a full numeric semantic
classifier, no model training. Do not enable by default until reviewed
validation; evidence conditions developed using calibration only.
No new dependencies. TIME/DATE/DURATION grammatical gaps untouched.

    python scripts/run_tests.py --target tests/test_integer_evidence.py --target tests/test_core_dev_evaluation.py --target tests/test_runtime_protection.py --target tests/test_runtime_policies.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m03-evidence --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m03-evidence.json
    python scripts/evaluate_core_dev.py --cache-dir .cache/regression --config hybrid_hard --config hybrid_hard_evidence --config hybrid_soft4_evidence --output outputs/core-dev-integer-evidence.json

Expected 54 targeted tests (19 new +35). Fixed diagnostic configs,
96 calibration rows only. Preserve original archive. Do not tune
on validation. Next M03B: review actual evidence errors, morphology
and compound/temporal linguistic inventory; M04 boundary composition.
Local execution pending.


## M03A verified — ec5c626

Archive123131.zip: 54/54 tests, 1.448 s; original 208/208 outputs,
156/156 contextual decisions match d20f3e0. No grammar or dataset
changes. Calibration only (96 records, 83 normalizable, 11 KEEP,
11 DEFER). All provisional.

| Config | Span /83 | Sentence /96 | KEEP /11 | DEFER /11 | Logical masked rows |
|---|---:|---:|---:|---:|---:|
| hard | 50 | 64 | 11 | 10 | 389 |
| hard + evidence | 66 | 81 | 11 | 11 | 601 |
| soft4 + evidence | 64 | 79 | 11 | 11 | 3485 |

Hard+evidence fixes 17 sentences, no previously correct sentence
regresses. 74/83 accepted candidates available unchanged; 62/64
chosen-group retention, 66/77 selective accuracy. Zero caller-lock
violations (2 locks), false protection (83 targets), unrelated edits.
Two boundary mismatches with correct sentence output remain.
Hard+evidence group spans: morphology 31/36, cardinal/digit 7/8,
temporal 5/8, compound 2/6, multiple 9/9, protection 12/16.
No independent accuracy or latency claim.

Remaining eight available-candidate failures: two PLL ranking errors
(025,029: conflicting numeral/noun Case); two hard-filter singleton
errors (040: predicted Nom; 083: predicted Fem); three semantic
abstentions (050,051 unaligned numeral; explicit_lock_date-guard
no accepted adjacent counted noun); one fraction scope limitation
(zero_denominator-control). Nine unavailable candidates: three TIME,
two DATE, four DURATION including two full-span boundary misses.
Zero-minute TIME output disagreement is a reading-policy review
item, not necessarily an invalid reading. Strict profile and gold
unchanged. Review compound animate accusative and time preposition
variants before claiming linguistic correctness.

## M03B — Counted-noun agreement hypothesis

Add opt-in morphology_strategy="agreement" (default dependency).
For exact bare positive CARDINAL and existing UD numeral relation:
prefer aligned adjacent common noun Dat/Ins/Loc for plain nummod;
never transfer governed Gen or any case for nummod:gov. Prefer
adjacent noun gender only for final 1/2 excluding 11/12. Unknown
or multiple-valued noun features cannot override. Preserve existing
animacy handling, lexical and semantic policy, candidate generation,
protection and ranking budgets. Trace original token features and
overrides when strategy active. This is a fallible parser-based
hypothesis, not a grammar guarantee; may hurt other cases. No
per-value rules, new dependencies, training, gold or default changes.

    python scripts/run_tests.py --target tests/test_morphology_agreement.py --target tests/test_integer_evidence.py --target tests/test_core_dev_evaluation.py --target tests/test_runtime_protection.py --target tests/test_runtime_policies.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m03-agreement --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m03-agreement.json
    python scripts/evaluate_core_dev.py --cache-dir .cache/regression --config hybrid_hard_evidence --config hybrid_hard_agreement --output outputs/core-dev-agreement.json

Expected 68 tests (14 new +54 existing). One fixed comparison on
calibration; no further per-record fitting. Local execution pending.
M03C next: approved DATE/TIME/DURATION case and reading policies,
candidate inventory and composed boundary design. M01 annotation
review and frozen validation still required. Do not enable new
policies by default on calibration evidence alone.


## M03B verified — 9e73896

Archive123131(1).zip: 68/68 targeted tests (1.543 s), original
LM-16 parity PASS. Calibration only, unchanged provisional gold.
Agreement vs dependency+evidence: 68/83 vs 66/83 spans,
83/96 vs 81/96 exact sentences, 68/77 vs 66/77 selective
accuracy, 190 vs 601 logical masked rows (-68.39%).
Corrects cal-025 and cal-029; no other changed success status.
KEEP 11/11, DEFER 11/11, zero caller-lock violations, false
protection and unrelated edits. Pre-filter recall 74/83,
retention 62/64, two partial-boundary edits. Not latency or TEST.
15 remaining incorrect targets: two singleton, three semantic
abstentions, one FRACTION scope, nine original candidate gaps.
Nine gaps include two complete DURATION boundaries, two DURATION
inflections, two DATE inflections, two TIME inflections, one
zero-minute reading-policy disagreement.

## M03C — Feature-conditioned temporal realization

Experimental opt-in temporal_realization=True / --temporal-realization.
After successful existing class/mode selection, realize grammatical
features from original local context using cached existing ordinal
and cardinal WFSTs. Supported narrow shapes: full dotted DMY date
under genitive preposition/event predicate, 24h HH:MM under о/об
(locative) or display predicate (accusative hour), single already
classified written duration with genitive unit and preposition.
Calendar and time validity retained; no arbitrary candidate generation
for unclassified/protected/abstained spans, no new primary boundaries.
Preserve other date/time components, significant digits and explicit
zero-minute field. The zero-minute omission in draft gold remains a
review item, not automatically a grammar error. No AM/PM, range,
multiunit or localized-date inflection extension in this batch.
No new grammar/FAR fingerprint change; explicit features reuse
existing graphs; no model training. Candidate appended only within
bounded existing selected alternative, no invented classifier score;
reconstruct exact source offsets and check protection again.
Initial candidate availability and final realized availability are
reported separately to avoid overstating original WFST recall.
Event predicate inventory is a limited heuristic, not general syntax.
No gold edits or default changes. Full compound boundary recognition
and oblique written unit coverage deferred to M04.

    python scripts/run_tests.py --target tests/test_temporal_realization.py --target tests/test_morphology_agreement.py --target tests/test_integer_evidence.py --target tests/test_core_dev_evaluation.py --target tests/test_runtime_protection.py --target tests/test_runtime_policies.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m03-temporal --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m03-temporal.json
    python scripts/evaluate_core_dev.py --cache-dir .cache/regression --config hybrid_hard_agreement --config hybrid_hard_temporal --output outputs/core-dev-temporal.json

Expected 84 tests (16 new +68 previous). Local execution pending.
Next M04: compound primary span coverage, typed source unit inflection,
compatible multi-span selection and preservation. Freeze linguistic
annotations before validation; no further tuning based on validation.


## M03C verified — c78da6e

Archive1231311.zip: 84/84 targeted tests (2.031 s); LM-16 baseline
parity PASS. Calibration: agreement 68/83 spans, 83/96 sentences;
temporal 74/83 spans, 89/96 sentences. Six successful realizations
(two DATE, two TIME, two DURATION). No changed MLM workload
(190 logical masked rows), no protection/unrelated-edit regressions.
Raw primary boundary and class-mode recall 81/83, raw candidate
recall 74/83; final candidate recall 80/83. KEEP 11/11, DEFER 11/11.
Two correct sentence outputs still have partial DURATION boundaries.
Seven incorrect sentences include three semantic abstentions, two
CARDINAL singleton errors, FRACTION scope and zero-minute policy.
All calibration annotations remain provisional.

## M04A — Lossless compound DURATION composition

Opt-in compound_composition=True / --compound-composition. Structural
refinement after selection/temporal realization and before final
verification: already selected bare positive CARDINAL + adjacent
unclassified written oblique plural duration unit. Closed source-unit
inventory of eight units in dat/ins/loc. Require numeral to match
existing feature-conditioned CARDINAL WFST form. No correction of
selected reading, no singular/final-one inference, no punctuation or
whitespace edits, no overlap with locks or other selected decisions.
Separate components VALUE/UNIT and source alternative ID in trace.
Keep raw classifier paths unchanged; append composed DURATION
alternative with no classifier path ID; retain exact spoken text,
verify reconstruction and protection independently. This is a
post-selection composition mechanism, not raw classifier coverage
or general joint decoding. Raw boundary recall remains unchanged;
report effective decision boundary recall and composed candidate
availability separately. Candidate costs are inherited bookkeeping,
not probability or new classifier score.

    python scripts/run_tests.py --target tests/test_compound_composition.py --target tests/test_temporal_realization.py --target tests/test_morphology_agreement.py --target tests/test_integer_evidence.py --target tests/test_core_dev_evaluation.py --target tests/test_runtime_protection.py --target tests/test_runtime_policies.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m04-composition --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m04-composition.json
    python scripts/evaluate_core_dev.py --cache-dir .cache/regression --config hybrid_hard_temporal --config hybrid_hard_composition --output outputs/core-dev-composition.json

Expected 99 targeted tests (15 new +84 existing). Local execution
pending. Expected hypothesis: improve full-span classification
without changing sentence output or original WFST metrics. Do not
claim improvement until evaluation. M04B general overlap/boundary
orchestration remains open; M05 audit all 13 classes and coverage
gaps, review annotations, freeze validation; avoid further tuning
on these calibration errors. No grammar, gold, model or default edits.


## M04A verified — 77ace2d

99/99 tests, 2.659 s, LM-16 parity pass. All 96 outputs identical
between temporal and composition. 76/83 correct spans, 89/96 exact
sentences, 83/83 effective boundaries, 82/83 final candidates,
81/83 raw boundaries, 74/83 raw candidates. 2 compositions,
0 extra/unrelated edits, KEEP/DEFER 22/22, 0 caller-lock violations,
190 logical masked rows. Provisional CAL only.

## M05A — release coverage evidence

See CORE-RELEASE-AUDIT.md for all 13 classes and proposed review
batches. Freeze experimental hybrid_hard_composition for comparison;
no new defaults. M04B general joint decoding deferred (scope decision
for review). Historical 192-slice matrix unchanged. Audit script joins
JUnit references and M04A CAL class metrics without claiming complete
coverage. Full regression and audit required. M05B review scope,
M05C balanced contextual supplement, M05D annotation freeze and
validation, then M06 independent evaluation.


## M05A verified — a8dbb57

Archive1231313131.zip: full regression 1685/1685, 57.508 s,
977 normalization comparisons, 94 candidate checks. Traceability
181/192 referenced slices pass, 9 lack references, 2 ambiguous
ORDINAL references (test_explicit_invalid shared by core02_local
and date_extended), 0 missing grammar paths. Qualified both
references; historical R/P/M/C unchanged.

## M05C — balanced all-class contextual supplement

User requested all classes. Replace 128-record proposal with 208
records: 16 per class, 104 families, 104 CAL/104 VAL. Per class
per split 7 NORMALIZE and 1 caller-lock KEEP; total 182/26.
Combined 400 sentences (200/200), original 192 intact.
Manual synthetic provisional gold, one target per record,
independent of engine predictions. Full methodology/linguistic
verification pending. Exact text authoring check against 258 tracked
old records before punctuation cleanup. Local validator includes both
historical generators and optional regression CSV; masked skeleton
warnings limited, external corpus ledger unavailable.
Evaluator default remains original; --dataset balanced or all.
Per-class metrics and null zero-denominator accuracy. Explicit
locks test copy enforcement, not automatic recognition. No grammar,
runtime, model, original gold or default strategy changes.

    python scripts/validate_balanced_dev.py --regression-csv outputs/core-m05-full/normalization-results.csv
    python scripts/run_tests.py --target tests/test_balanced_dev.py --target tests/test_core_coverage_audit.py --target tests/test_core_dev_evaluation.py --output-dir outputs/core-m05c --cache-dir .cache/regression
    python scripts/evaluate_core_dev.py --dataset balanced --cache-dir .cache/regression --config rules --config hybrid_hard_composition

Expected 13 targeted tests (5 new +4 audit +4 evaluator).
104 CAL rows per config; 91 normalizable, 13 caller locks.
Outputs core-balanced-dev-audit.json and
core-dev-balanced-calibration-evaluation.json.
Local verification pending. M05B/M05D: review class-level gaps and
approve gold in groups, then freeze before validation. No tuning
on validation or independent TEST.


## M05C verified — ca0549d

Archive12312313113.zip: 13/13 tests, 1.646 s. Balanced integrity
208 records, 104 families, 1779 historical rows, 0 exact conflicts,
0 cross-split target surface overlap, 8 masked skeleton groups.
All 208 provisional. CAL rules 51/91 spans, 65/104 sentences;
hybrid_hard_composition 71/91 spans, 85/104 sentences; 13/13 locks
each, 0 false protection/unrelated edits, 1 boundary mismatch.
Final candidate recall 80/91 hybrid vs 74/91 rules. 34 logical
masked rows; no latency or independent TEST claim.
M05B review: CORE-BALANCED-REVIEW.md records class results and
nine grouped decisions; audit_balanced_failures.py separates
candidate gaps and selection errors using fixed report/dataset hash.
No changes to runtime, defaults, grammar or annotations. Proposed
three implementation batches NUM, REAL, LEX after policy review.
M05D complete grouped review and freeze all 400 annotations,
then fixed validation. External exposure screening pending.


## M05B-NUM — bounded numerical context experiment

User approved proceeding with the numerical batch. Prior balanced CAL
(71/91 spans, 85/104 sentences) is fixed. Seven errors in the actual
report: grouped CARDINAL (cardinal-04-1), bare ORDINAL (ordinal-03-1/2),
localized ORDINAL (ordinal-04-1), FRACTION (fraction-01-2/02-1/02-2).
No gold changes. New opt-in numeric_context (hybrid_spacy_pll only),
hybrid_hard_numeric comparison preset includes M04A and M03 features.

- Grouped CARDINAL: restricted quantity predicate plus adjacent
  Gen/Plur noun, select existing exact cardinal relation.
- FRACTION: explicit fraction declaration or bounded partitive
  predicate and aligned Gen/Sing noun. Select unique lowest-cost
  existing fraction reading; no date-cue/negation override.
- ORDINAL: narrow floor/level locative and queue-rank constructions;
  localized already typed English suffix with adjacent singular noun
  case/gender. Reuse explicit ordinal WFST, validate English suffix.
  Add exact-span ordinal candidate if absent, no classifier path score;
  zero bookkeeping cost is not a probability. No general bare ordinal
  grammar, Roman inference or generic syntactic ordinal detector.
- Protection, existing anchored rules, unclassified guards, candidate
  budgets retained. Local parser cached once per sentence. Unknown
  contexts delegate to existing selector; no new boundaries. Raw
  analysis separate from augmented hypotheses. Record numeric trace,
  report final candidate availability separately. No model or default
  changes. These are narrow calibration-derived hypotheses, not claims
  of broad grammatical coverage.

    python scripts/audit_balanced_failures.py
    python scripts/run_tests.py --target tests/test_numeric_context.py --target tests/test_balanced_failure_audit.py --target tests/test_integer_evidence.py --target tests/test_morphology_agreement.py --target tests/test_runtime_protection.py --target tests/test_packaged_runtime.py --target tests/test_core_dev_evaluation.py --output-dir outputs/core-m05b-num --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m05b-num.json
    python scripts/evaluate_core_dev.py --dataset balanced --cache-dir .cache/regression --config hybrid_hard_composition --config hybrid_hard_numeric --output outputs/core-dev-balanced-numeric.json

Local verification pending. Compare paired outcomes, including any
regressions; do not presume all seven are fixed. M05B-REAL next,
then LEX and grouped annotation review/freeze. No VAL tuning.


## M05B-NUM verified — 9e3da48

2312312313.zip: 81/81 targeted tests, 4.320 s, original parity PASS.
Balanced CAL: 78/91 correct spans vs 71/91, 92/104 sentences vs
85/104; all seven targeted errors corrected, no regressions. Eight
numeric resolutions (three generated ordinal forms), final candidate
recall 83/91, raw candidate recall 74/91, selective accuracy 78/84.
13/13 locks, zero false protection/unrelated edits; one boundary
mismatch (LETTERS). 0 vs 34 logical masked rows, not absence of
neural semantic/parser work or a latency claim. All provisional.
Remaining 13 span errors: DECIMAL 2 (one acceptable-variant review),
MONEY 1, MEASURE 2, DATE 1, ABBREVIATION 5, LETTERS 1, SYMBOL 1.

## M05B-REAL — feature-conditioned quantity/date realization

Opt-in quantity_realization / --quantity-realization. Preset
hybrid_hard_real includes M05B-NUM. Reuse the existing realization
edit gate via a callback, not a separate reconstruction mechanism.
No default changes. After semantic selection, require complete
source shape, recognized registry unit, bounded local grammatical
evidence and matching base candidate. Support unsigned ungrouped
comma decimals (1..6 fractional digits), explicit genitive
context, integer MEASURE symbolic unit aliases, explicit UAH
major/minor compound under payment predicate (accusative), and
full textual date in genitive event/preposition context.
Use existing cardinal and ordinal feature WFSTs, denominator,
currency and measure resources; preserve decimal width, values,
currency and unit identities. No other currency accusative
inventory, arbitrary compound quantities, ranges or signed
decimals added. No inference for abstained or protected spans.
Trace final realizations separately from raw candidate inventory.
Keep accepted і/й variants as review decision; no gold changed.
Hypothesis: five more correct spans/sentences (83/91,97/104);
not measured yet. Local verification pending.

    python scripts/run_tests.py --target tests/test_quantity_realization.py --target tests/test_temporal_realization.py --target tests/test_numeric_context.py --target tests/test_compound_composition.py --target tests/test_core_dev_evaluation.py --target tests/test_runtime_protection.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m05b-real --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m05b-real.json
    python scripts/evaluate_core_dev.py --dataset balanced --cache-dir .cache/regression --config hybrid_hard_numeric --config hybrid_hard_real --output outputs/core-dev-balanced-real.json

19 new test cases; local model/grammar execution pending.
Next LEX, then M05D grouped gold review and freeze. Re-evaluate
original CAL for regression before freeze, and only then VAL.
No model training, grammar resource or dataset mutation.


## M05B-REAL verified — 5e58a35

Archive43421414.zip: 91/91 tests, 5.413 s, original parity PASS.
Balanced CAL 83/91 spans, 97/104 sentences, vs 78/91 and 92/104
NUM. Five new realizations: decimal genitive, two measure
genitives, UAH composite accusative, textual DATE genitive.
Final candidate recall 88/91, raw 74/91, selective accuracy 83/84.
13/13 locks, zero false protection/unrelated edits, one boundary
mismatch. Zero logical MLM masked rows; not a latency or no-neural
claim. Eight remaining span errors: one DECIMAL accepted-variant
review, five ABBREVIATION, one LETTERS, one SYMBOL. All provisional.

## M05B-LEX — bounded lexical refinement

Opt-in lexical_context, hybrid_spacy_pll only. hybrid_hard_lex
includes NUM and REAL. Post-selection, before final protection
verification. Reuse existing lexical registries. Whole unclassified
sentence-initial titlecase graphic abbreviation -> unique registered
expansion with initial capitalization. No arbitrary word casefolding
or uppercase expansion. Ambiguous existing ABBREVIATION candidates:
parse substituted single-word readings locally, require exact
nominative singular NOUN, nsubj and adjacent agreeing predicate;
choose only unique supported reading. Maximum four candidates per
span and sixteen cached candidate parses per sentence. No model
training; parser is fallible, abstain without unique evidence.
Ambiguous SYMBOL in explicit symbol-name context -> unique
registry default if present in existing candidates; provisional
naming convention, not general symbol semantics. Selected terminal
ABBREVIATION single letter under explicit letter/exercise mention
-> LETTERS plus punctuation; require identical sentence output.
Preserve all raw classifier paths, separate refined alternatives
with no path ID and bookkeeping cost only; verify original source
reconstruction and protection. No unknown-span substring edits,
no override of explicit caller locks, no new default behavior.
No gold changes, including valid decimal і/й discrepancy.
Hypothesis: up to seven additional correct spans, six sentences,
90/91 and 103/104. Not a measured result.

    python scripts/run_tests.py --target tests/test_lexical_context.py --target tests/test_numeric_context.py --target tests/test_quantity_realization.py --target tests/test_temporal_realization.py --target tests/test_compound_composition.py --target tests/test_core_dev_evaluation.py --target tests/test_runtime_protection.py --target tests/test_packaged_runtime.py --output-dir outputs/core-m05b-lex --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-core-m05b-lex.json
    python scripts/evaluate_core_dev.py --dataset balanced --cache-dir .cache/regression --config hybrid_hard_real --config hybrid_hard_lex --output outputs/core-dev-balanced-lex.json
    python scripts/evaluate_core_dev.py --dataset original --cache-dir .cache/regression --config hybrid_hard_composition --config hybrid_hard_lex --output outputs/core-dev-original-lex.json

15 new targeted test cases (106 total expected). Local execution
pending. Check both calibration sets before M05D; no validation
or TEST inference. M05D: grouped linguistic and reading-policy
review of 400 records; freeze version and configuration. No further
example-specific calibration rule cycle planned.


## M05B-LEX checkpoint and fix

sdasdfasdfasfa32.zip, revision bb5da33: 105/106 targeted tests,
5.350 s, one assertion failure (initial_expansion for Р-н),
zero test errors/skips. Original parity PASS. Balanced CAL:
90/91 spans, 103/104 exact sentences, seven lexical refinements,
91/91 final candidate and effective boundary recall, 13/13 caller
locks, zero false protection, extra/unrelated edits. Six changed
sentence outputs, no target regressions. Only decimal і/й reference
discrepancy remains. Original CAL: all 96 outputs identical,
76/83 spans, 89/96 sentences, KEEP/DEFER 22/22, 190 logical masked
rows, no target regressions. All annotations remain provisional.

Fix the titlecase graphic abbreviation shape: permit zero lowercase
letters before the hyphen, but retain at least one lowercase letter
for dotted forms. Registry membership, unique EXPAND reading, source
position, candidate and protection checks are unchanged. Preserve
the failed positive test and add three negative controls (unknown
one-letter hyphen form, personal initial, uppercase hyphen form).
No changes to gold, defaults, grammars or model. Expect 109 targeted
tests after correction, pending local execution. Re-run both CAL
comparisons and parity under the corrected revision before M05D.
The previous balanced result did not exercise Р-н (VAL); do not
evaluate VAL until annotation review/freeze. No further calibration
optimization planned.


## M05D batch — v0.2 review candidate and freeze protocol

User reports corrected LEX tests all pass (71db8d6); no new report
archive supplied. See CORE-DEV-FREEZE.md and data/core-dev-v02-review.json.
400 records unchanged input/partition, 419 targets, 12 annotation
corrections, original v0.1 immutable. Combined shared skeletons 11,
shared target surfaces 2. AI-assisted review, not independent
linguistic certification. Freeze script audits full history,
pins source/runtime/overlay/head/environment, requires explicit
author approval flag. Fixed v0.2 CAL and VAL evaluator protocol
rules vs hybrid_hard_lex, no provisional override. Validation
remains unexecuted. All runtime and grammar files unchanged.
Local tests, exposure audit, authorization and evaluation pending.
M06 next after reporting frozen DEV; no further tuning on VAL.


## M05D/E verified — d4059a4

Archive2412313.zip: 31/31 targeted tests, 0.771 s. Authorized
freeze manifest matches both reports and dataset/runtime identity.
400 sentences, 419 targets, 1587 historical rows, zero exact
conflicts; 11 shared masked skeleton groups, 2 shared surfaces.
CAL rules 64/174 spans, 91/200 sentences; hybrid 168/174,
194/200. VAL rules 73/175, 97/200; hybrid 153/175, 177/200.
VAL 80 paired improvements, 0 regressions; KEEP/DEFER 35/35
hybrid; 0 lock violations/false protection/unrelated edits.
VAL macro span 85.47% hybrid, 62.44% rules. See
CORE-DEV-V02-RESULTS.md. Retain frozen results; no VAL tuning.

## M06 — independent evaluation design

See CORE-INDEPENDENT-EVALUATION.md. Proposed common dissertation-wide
TEST, separate reserved corpus and exposure screening; freeze
comparison methods and metric protocol, then evaluate. Existing
conservative Rules is not deterministic routed WFST or separate
regex baseline. External TEST and baseline artifacts are unresolved
dependencies. No runtime or gold changes in this branch.


## M06A — intake validated, workstream location corrected

Researcher reports 5/5 intake tests, 0.001 s and 600 unannotated
natural sample records (100/source), under dissertation preparation
commit 31f3bf8. Keep existing private manifest unchanged.
All future work in nemo-uk only. Port protocol, exposure inventory
and intake script/tests into this branch; external reserve remains
read-only and is explicitly passed by --reserve-dir.
--verify-existing checks the existing sample without regenerating
or overwriting it. See CORE-TEST-PROTOCOL.md.
TEST-01–03 complete (researcher-reported); TEST-04 exposure screening
next. No independent TEST labels/predictions or runtime changes.
Local verification of relocated tooling pending.

## TEST-04A — exposure diagnostic implementation

Expanded historical inventory, private ledger contract and streaming natural
sample audit with synthetic tests. No runtime changes or TEST data committed.
Local test execution pending. TEST-04B: source-specific ledger extraction,
coverage/alias review and local screening; then custodian adjudication.
No annotation release yet.

## TEST-04B1 — tracked-source extraction

Researcher reports all TEST-04A tests passed (5+8 expected). Pinned
allowlist and schema-specific exporter added; see CORE-TEST-EXTRACTION.md.
Partial export only; local tests and export pending. TEST-04B2: resolve
missing historical, generated, fixture and training inputs before audit.

## TEST-04B1 local export and correction

Researcher reports 38 ledgers, 26829 exposure rows, 26168 source rows,
one failure, seven declared missing entries. Likely 17 regression probes
with input/no id schema; dedicated adapter and versioned export option.
Preserve v1; run v2, verify failure identity and aggregate totals. Local
export tests not yet reported. TEST-04B2 remains required.

## TEST-04B1 complete; TEST-04B2a inventory survey

Researcher reports corrected v2 export: 39/39 ledgers, 26846 exposure
rows, 26185 source rows, zero failed sources, six missing categories.
Preserve both exports; no TEST release. B2a surveys 89 historical
artifacts by digest/count and schema, with eight synthetic contract tests.
See CORE-TEST-HISTORICAL-EXPOSURE.md. Local verification pending.

## TEST-04B2a survey reported; B2b direct export

4/89 artifacts covered, 50 verified, 35 missing; 246418 verified
source rows. Survey test 7/8, macOS symlink assertion fixed only.
B2b streaming supplementary export into v3, eight synthetic tests.
235466 direct-field rows expected, 10952 metadata/other pending
inspection. No TEST data, runtime changes or release. Local tests
and export pending. Preserve v1/v2 and survey.

## TEST-04B2b verified export; B2c reconciliation

v3 user-reported 262312 exposure rows, 45 ledgers, zero failures;
235466 historical rows exported, 10952 unresolved. B2c adds nested
manual review and scoped same-run silver sample_id log reconciliation,
eight synthetic tests. No global ID matching, no TEST access.
Local execution pending; existing v1-v3 immutable.

## TEST-04B2c verified; B2d legacy recovery

v4: 267015 rows, 47 ledgers, 4703/4703 references resolved, 6249
unresolved. B2d uses historical audit's orig_text field and hash-matched
DEV blobs from pinned revisions; eight tests, local execution pending.
No guessed ID joins, runtime changes, or TEST access.

## TEST-04B2d complete; B3a additional exposure

v5 reported 276346 exposure rows, 124 ledgers, all 89 historical
artifacts recovered, zero missing/unresolved/failures. B3a pinned
archive views, digest-verified B02 fixture reconstruction, neural
probes and EXP-02 inputs. See CORE-TEST-GENERATOR-NEURAL-EXPOSURE.md.
Local tests/export pending. Scale payloads and local training/fixtures
remain open; no TEST release.

## TEST-04B3a verified; B3b final known-source batch

v6: 324368 exposure rows, 142 ledgers, 48022 added; B02 digest
verified by successful export. B3b reconstructs numeral inputs and
B03 probes, optional hash-pinned historical scale data and explicit
pre-TEST regression CSV. Remaining local and external exposure gaps
must be recorded; no claim of complete coverage. Local tests pending.

## TEST-04B3b reported; TEST-04C1 preliminary screening

v7: 344330 exposure rows, 148 ledgers; added 19962 rows (19926
numeral fixtures and 36 compound probes). No regression or scale
payload rows supplied. Known historical inventory recovered; global
exposure gaps remain. See CORE-TEST-PRELIMINARY-SCREENING.md for
custodian-only diagnostic. Original certification gate remains intact.
No runtime changes, annotation release or inference.

## TEST-04C1 reported; preliminary review D0

600 natural excerpts: 20 flagged (17 passage, 14 shingle, 11 both),
580 unflagged; zero exact/document/group matches. 148 ledgers,
344330 rows. 13 declared missing entries and one missing role.
Add private reproducible conflict evidence preparation with 5 synthetic
unit tests. C2 coverage closure and final D adjudication remain open;
no TEST annotation release or inference.

## TEST-04D0 reported; C2 decision register

20 private review cases, 295 evidence groups, 466 occurrences.
Concentrated Rada 17, social 2, news 1; historical corpus 20 and
legacy 17. No adjudication inferred. Consolidate stale/overlapping
missing categories in CORE-TEST-COVERAGE-CLOSURE.md. Researcher
approval needed for hold vs review and any revised evaluation scope;
strict gate remains closed. No TEST changes.

## C2 historical scale discovery

Researcher prefers individual review, scale availability unknown.
Read-only manifest/payload hash locator added, one synthetic test.
No changes to intake or certification gate.

## C2-02 partial closure: dev10 identified

Uploaded baseline DEV archive: all four JSONL files match pinned
tracked exposure; synthetic preserve 10000 and manifest match dev10
qualification hash map. No additional text ledger needed. Three scale
runs remain unlocated; membership/alias coverage still open.

## D1 deferred

Researcher reports HTML/other formats in many review records and
requests deferral. Preserve all 20 pending flags and original intake.
No exclusions or replacements; distinguish suitability from exposure.
Return to C2 or DEV-only comparative evaluation preparation. TEST gate
remains closed.

## M06B-01a — DEV-only common comparison

TEST deferred; use 185 no-caller-lock v0.2 calibration records,
15 caller-lock rows reserved for separate track; no VAL rerun.
Common interchange, B0/B2/B3/H1 local adapters and text scorer,
B1/N1 pending. See CORE-DEV-COMPARISON.md. Six synthetic tests,
local execution pending. No normalization changes or TEST release.

## M06B-01a reported; 01b next

185 CAL no-lock rows. B0 exact 16/185, WER 502/1126, CER 3250/8028;
B2 exact 95/185, WER 191/1136, CER 731/8081. Paired +90/-11.
B3/H1 next on identical bundle; B1/N1 pending. Unit-test count
not separately reported. No changes to methods, VAL or TEST.

## M06B-01b reported; M06B-02 adapter

185 CAL no-lock rows: B3 exact 78/185, WER 236/1136, CER 1461/8081;
H1 exact 180/185, WER 7/1136, CER 37/8081. B2->H1 +87/-2,
B3->H1 +102/-0. B1 pinned independent v0.6.0 Core adapter added
with 5 synthetic tests. Local execution pending; N1 remains open.
No normalization changes or TEST access.

## M06B-02 import correction

5/5 original adapter tests reported; B1 origin guard failed before
inference. Resolve temporary root and require exact canonical package
origin. Two additional synthetic tests. Retry B1 only, then score;
existing four methods unchanged. Local verification pending.

## M06B-02 reported; N1 scope blocker; M06C-01

B1 107/185 exact, WER 174/1129, CER 888/8067; B1->H1 +73/-0.
Five methods compared on common CAL. N1 full Core checkpoint not
available in inspected pinned neural repo; B02 detection-only,
numeral joint closed-scope. Do not mislabel as full neural baseline.
Proceed with eight intermediate predeclared ablations, B3/H1 reuse;
4 synthetic tests added, local execution pending. TEST remains sealed.

## M06C-01 reported; M06C-02a

All ten ablation configurations complete, exact counts
78/126/129/148/150/162/162/169/174/180 of 185. Adjacent paired
changes and WER/CER recorded. Next warm sequential performance
benchmark on five scored methods, fresh process each, three repeated
passes, strict quality-output equivalence. Five synthetic tests;
local execution pending. N1 and TEST remain blocked.

## M06C-02a reported; consolidated DEV checkpoint

Five methods completed 555 warm calls each with output equivalence.
H1 MPS median 3.890 ms, p95 44.481 ms, 84.586 service records/s.
B1 CPU median 0.794 ms, p95 1.088 ms. Quality, ablation and
performance consolidated in CORE-DEV-CONSOLIDATED.md. DEV checkpoint
complete for available methods; N1 and independent TEST remain open.
Raw local artifacts and unit-test counts not independently checked.
No method or TEST changes.

## v1.0.0 research snapshot and OPT-01

Release branch at b52deed, optimization branch separate. No tag-write
connector; local annotated tag required. See CORE-V1-FREEZE.md.
Observational H1 profile harness, nested timing, neural workload,
cache and memory diagnostics, output equivalence; six synthetic tests.
Local measurement pending. No changes to runtime, grammar or TEST.

## OPT-01 completed (researcher-reported)

370 warm H1 MPS calls; output equivalence, median 3.983 ms,
p95 44.578 ms. Encoder+MLM 45.84%, WFST analysis 45.63%,
parser 5.76%. Six PLL calls/370 account for 29.17% wall time.
Warm provenance 114 hits, zero misses. Prioritize OPT-04A
masked-position projection, OPT-03A/B WFST reuse, OPT-05A
encoder pooling, then OPT-02 routing. See OPT-01.md for measured
results and gates. No optimization or TEST changes in this commit.

## OPT-04A — H2a masked-position projection

Separate experimental provider, frozen H1 runtime and grammar untouched.
Full PLL, same masks, weights, vocabulary and batches. Validate scores,
rank, decisions, output, workload; fresh-process warm performance and
memory diagnostics. Five tests including tiny random XLM-R; local
execution pending. See OPT-04A.md. No TEST or production acceptance.

## OPT-04A reported; OPT-03A next

H2a DEV equivalent, 185/185 outputs, 20 score pairs, zero rank/decision
mismatches; projected logits -92.28%, observed peak host RSS -19.19%,
mean warm latency -1.54% (single process trial). Retain experimental
candidate. OPT-03A H2b = H2a + bounded exact surface-probe cache;
full analysis and decision equivalence, warm/empty-cache tracks.
Six synthetic tests, local execution pending. Frozen runtime unchanged.

## OPT-03A reported; OPT-03B next

H2b DEV equivalent; warm mean -23.07%, P95 -42.71%, 616/684
cache hits, empty-cache mean -7.64%. Retain H2b candidate.
H2c experimental reuse of one classifier lattice for N-best and
single-best extraction, preserving tie handling. Six tests;
local qualification pending. No frozen runtime or TEST changes.

## OPT-03B reported; OPT-05A next

H2c DEV equivalent; classifier composition 1110 -> 555, path stage
-41.67%, mean warm -6.82%. H2d adds sentence-only encoder pooling;
preserve target validation and exact semantic scores. Four tests,
local qualification pending. No runtime/grammar/TEST changes.

## OPT-05A reported; OPT-04B next

H2d DEV equivalent, exact semantic scores, pooled vectors 120 -> 60,
encoder time -3.20%, warm mean -0.28%. Retain removal of unused work.
H2e tests equal-length cross-candidate packing, same PLL and masked
rows, reduced forward batches if feasible. Five tests; local
qualification pending. No frozen runtime or TEST changes.

## OPT-04B reported; OPT-02 review; OPT-10 next

H2e equivalent; 93 -> 81 forward batches, same 570 masked rows,
mean warm -0.83%, peak host RSS +9.50% (single trial). Optional.
Existing conditional routing reviewed; no justified equivalent new
routing rule, defer quality-changing policy. OPT-10 controlled
H1/H2d/H2e three-block comparison, rotate process order, warm and
initially-empty probe-cache tracks. Two synthetic tests; local
execution pending. OPT-11 integration and OPT-12 freeze follow.
Frozen runtime/grammar and TEST unchanged.

## OPT-10 reported; OPT-11 integration

All six gates passed over three rotated blocks. H1/H2d/H2e warm
means 11.552/8.066/7.374 ms, paired reductions 30.16% and 36.16%
vs H1. H2e 135.60 service records/s, median peak RSS +5.29% vs
H1. Preferred optimized profile H2e; H2d alternative; H1 legacy
API default. Separate native integration branch, no TEST changes.

## OPT-11A native profiles

Native h1/h2d/h2e config and CLI, instance cache, single lattice,
masked projection, sentence-only pooling, optional packing. H1
API default preserved. No global runtime patches. Separate integration
branch; local equivalence/regression gate pending. No TEST changes.

## OPT-11B validation gate

Guarded installed overlay update; native H1/H2d/H2e validate
against saved OPT-10 block01 worker artifacts. Five unit tests,
local integration checks pending. OPT-12 not authorized yet.

## OPT-11 reported; OPT-12A release gate

Native h1/h2d/h2e equivalent on 185 CAL, exact scores vs respective
OPT-10 variants, zero mismatches/errors. H2e native smoke mean
6.468 ms vs H1 9.714 ms. OPT-12A adds API stress and requires
full regression report before tag. No runtime/grammar/TEST edits.

## OPT-12 release qualification complete

Archive verified: 1891 tests passed, zero failures/errors/skips;
22 stress cases, two passes x three profiles, identical fingerprints;
9 invalid inputs rejected. No stress PLL pairs. OPT-10/11 evidence
hashes checked; runtime unchanged. v1.1.0 research release freeze,
release branch and local tag procedure. Next: Standard Extension on
separate branch. Independent TEST and production acceptance pending.
