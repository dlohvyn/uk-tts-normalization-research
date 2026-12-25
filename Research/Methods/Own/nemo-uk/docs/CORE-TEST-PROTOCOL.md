# Common independent Standard Core TEST — M06A intake v1

Status: preparation protocol; no TEST gold or inference produced.
Canonical methodology: TN_RESEARCH_BASELINE_v1.0 (RES-01, 2026-12-12),
TN-DATASET-SCHEMA.md, TN-ANNOTATION-GUIDELINES.md, RP-01–06.
Use the thirteen Core classes including SYMBOL. Do not silently map
legacy UKTN v0.2 VERBATIM/MATH/IDENTIFIER labels to Core classes.
Legacy UKTN DEV/Validation remain exposure assets, not TEST gold.

## Reserved source

balanced-raw-corpus-v2.0, pinned repository revision 5c440b896050c1d8c5ff24cdd0d162d2636644dd.
Manifest reports 9000 excerpts: 1500 development, 3000 validation,
4500 TEST; six sources, 750 TEST excerpts each. Existing reserve
audit reports disjoint documents/groups and byte ranges, exact and
passage/shingle screening against documented prior usage. This is
historical evidence, not a new audit of subsequent model training.
Use the pinned TEST file, never development/validation reserves.
Do not open TEST text in the method-development conversation.
The dataset custodian runs intake locally.

## Sampling and quotas

Natural: preselect 600 raw excerpts, 100 per source, one document
and group per selected excerpt, deterministic SHA256 ranking.
No selection by model output, class density, or method success.
No post-selection replacement merely because an excerpt has zero
TN spans. Preserve raw text/provenance; if literal source markup or
unsupported language needs preprocessing, define and apply one
common documented transform with coordinate mapping, or mark hold.
Keep predeclared ordered reserve replacements only for independently
documented unusable/contaminated source, before any inference.
Do not silently truncate long excerpts. Report exclusions and actual
denominators. Sample is source-balanced, not corpus-representative.

Targeted: supplement the natural annotation with independently
authored or reserved examples until at least 50 approved positive
targets per each of 13 classes (650 overall minimum). Do not change
natural sample to meet class quotas. For each class plan basic
format, morphology/context, and supported complex/locale strata;
use actual class specs, not engine coverage to choose cases.
Avoid reusing generator functions to derive reference readings.
If natural counts meet a quota, report remaining targeted coverage
requirements separately. No guarantee of 650 distinct sentences.
Controls: 150 dedicated records, proposed 50 intentional KEEP,
50 underdetermined/unsupported DEFER, 50 verified negatives.
Keep these apart from positive class denominators; natural negatives
also reported separately. Preserve group membership for analysis.

## Annotation contract

Use canonical JSONL id,text,spans[start,end,class,targets] plus
established optional locale, features, patterns, reading_mode and
provenance. Unicode code-point offsets; original text untouched.
No new Core classes or mode mapping inferred from runtime traces.
Full output alternatives require explicit jointly valid references,
not unrestricted Cartesian combinations. Keep separate control
sidecar keyed by id with KEEP/DEFER intervals, reasons, and whether
caller metadata is supplied. A verified negative requires an actual
negative review; unsupported or unresolved is not PLAIN.
Pin strict preserve semantics, zero fields, currency identity and
RP-01–06. Independent linguistic review and adjudication are needed
before claiming Gold. Retain AI-assisted drafts with honest status.
Annotators see source/context and standards, not runtime outputs.

## Exposure gate (required before annotation release)

Screen against all previously exposed raw and generated inputs:
Core DEV 1000, Synthetic DEV 10000 and gap 68 (same-input union
exports are not additive), legacy UKTN DEV 3081 and Validation 1000,
all NeMo DEV/VAL and historical generated/regression cases,
separate regex/rule-based fixtures and experiments, neural training/
calibration/validation/qualification and earlier corpus usage.
Pin paths, revisions, byte hashes, counts, role and document/group/
template IDs in updated exposure inventory. Include locally stored
generator/experiment outputs; Git tree alone is insufficient.
Use NFC casefold whitespace exact, document/group/known aliases,
shared 12-token passages and 85% five-token shingle containment
(minimum four shared shingles) per historical reserve policy,
plus exact masked skeletons where annotations exist. Investigate
short template/semantic matches separately; no claim of full
pretraining-corpus exclusion. Resolve conflicts before release,
not after seeing results. Missing inventories block certification.

## Separation and custody

Keep reference files and exposure decisions local to custodian,
not in NeMo method-development branch. Runtime adapters receive
only id,text,declared input locale and optional caller locks for a
separate metadata-aware track. Gold spans/classes/modes/targets
never supplied for end-to-end inference. Freeze methods (including
neural checkpoint and training ledger) before exporting TEST inputs
to them. Seal reference, input, provenance and manifest hashes;
score immutable predictions offline. No TEST-based tuning.
Common natural/targeted/control strata and canonical exact/WER/CER,
native span metrics where supported, paired comparisons by group.
Follow legacy Validation evaluation-policy definitions where
compatible with new Core schema; do not use legacy labels as gold.

## Local intake and custody (no model execution)

All further M06 work and tooling live in nemo-uk, per researcher
instruction. The existing external dissertation-research repository
is a read-only data source; no TEST reserve or reference text is copied
into nemo-uk. Earlier preparation commit 31f3bf8 is retained as
historical provenance, not a required working branch.

Researcher-reported local results for 31f3bf8:
5/5 sampling contract tests passed (0.001 s), sample_count 600,
100 per each of six sources, UNANNOTATED_CUSTODIAN_SAMPLE.
Existing manifest: $HOME/tn-test-private/natural-intake.json.
Do not regenerate or overwrite it.

From nemo-uk root, optional read-only verification:

    python tests/test_core_test_intake.py
    python scripts/prepare-core-test-intake.py --reserve-dir /absolute/path/to/dissertation-research/datasets/balanced-raw-corpus-v2.0 --verify-existing "$HOME/tn-test-private/natural-intake.json"

The original sampling algorithm, pinned reserve hash, seed, quotas
and manifest schema are unchanged. Only repository paths, explicit
external reserve argument and read-only verification mode are new.
Local verification of the relocated script remains pending.
Return aggregate output only; do not send TEST IDs or content to
method-development conversation. TEST-04 complete exposure screening
is next. The exposure inventory remains a draft, not certification.
No TEST annotations, raw inputs or predictions have been committed.

## TEST-04A diagnostic implementation

See CORE-TEST-EXPOSURE.md for private ledger contract and commands.
Expanded inventory includes historical manifest usage inputs. No clearance,
annotation, inference or automatic replacement. Source export adapters,
short-template review and custodian adjudication remain pending.

## TEST-04C1 preliminary diagnostic

Use v7 (148 ledgers, 344330 reported exposure rows) for a partial
coverage scan before closing the exposure gate. See
CORE-TEST-PRELIMINARY-SCREENING.md. No certification, annotation,
replacement or inference is authorized by the diagnostic.
