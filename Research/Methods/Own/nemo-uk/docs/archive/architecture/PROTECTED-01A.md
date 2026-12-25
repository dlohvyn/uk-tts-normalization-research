# PROTECTED-01A / ARCH-06B — Protection policy and contextual DEV supplement

Status: draft protection policy; Core digit-only identifier decision accepted by user.
48 provisional hand-authored synthetic records.
No grammar, selector, runtime or historical gold edits. No independent TEST.

## Taxonomy and action

Existing 13 Standard Core classes; IDENTIFIER/ELECTRONIC remain
General Extension. Preserve known semantic class when not verbalized.
KEEP is a reading/action policy, not a semantic class; PLAIN is ordinary
text, not a synonym for an unsupported entity (METHODOLOGY-ALIGNMENT).
Proposed actions: NORMALIZE, KEEP (intentional exact copy), DEFER
(unresolved/unsupported, copy for this pass; eligible for later approved
resolver). New diagnostic annotation layer, not a silent schema change.

Profile protected_written_v1_draft preserves opaque identifiers/electronic
strings when exact written form is requested by the profile; explicit
caller locks always override normalization. Invalid complete entities
are kept unchanged, not repaired. Unsupported valid entities defer.
Underdetermined meanings defer. Digit-only identifiers with sufficient contextual evidence may normalize
as DIGIT in Standard Core, without requiring an explicit read-aloud
instruction. See Core fallback decision below. Do not blanket-protect
numbers or assume all mixed letter/digit strings should be spoken. General Extension verbalization may later
be enabled in a distinct profile. Exact written copy is not a claim
about how the acoustic TTS backend will pronounce the string.

## Future protection contract

1. Caller supplies original-source [start,end) code-point locks; validate
   surface, bounds, non-overlap; reject malformed lock specification.
2. High-precision opaque-pattern recognition before numeric extraction;
   context-sensitive numeric IDs resolved at semantic selection.
   Complete structural span, internal separators included, ordinary
   surrounding punctuation excluded. Explicit lock > recognized complete
   entity > partial component. Ambiguous overlaps defer without edits.
3. Assess validity and support separately from class, using approved
   constraints (calendar, denominator, minor currency composition).
   Never infer correction.
4. Reject ANY edit intersecting KEEP, including exact-span alternative,
   child/larger span and fallback results. DEFER may escalate by policy;
   explicit lock cannot be lifted by MLM/SLM/LLM. Remote fallback does
   not receive protected contents without separate authorization.
5. Preserve source substring exactly (case, punctuation, whitespace,
   zeros, Unicode). Validate reconstruction using original offsets;
   no placeholder substitution without a proven offset map.
   Unrelated spans remain eligible.
6. Expose action, reason, class if known, boundary, evidence and source.
   Existing guards serialize as name tokens; unclassified and protected
   cannot currently be reliably distinguished. Hypothesis analysis
   blocks some partial overlaps but no general explicit-lock contract.
   Implement after annotation review and contract tests.

## Dataset design

48 records, 24 paired contrast families, 24 calibration/24 validation.
Separate supplement to proposed 144-record contextual morphology DEV
in ARCH-06B; not a replacement. Guard or unchanged control paired with
normalization control; some surfaces repeat intentionally within family.
Opaque alpha/numeric IDs, versions, file names, URLs/emails, caller locks
over normalizable classes, invalid values, unsupported technical units,
ambiguous colon/slash, plain text and mixed KEEP/normalization sentences.
Counts: {"KEEP":18,"NORMALIZE":33,"DEFER":4} targets; 9 mixed action records.
Exact target surface overlap across partitions: [].

Retain lm-dev evaluation fields id,text,targets,accepted_outputs,
format_locale. Target adds action, semantic_class (null if unresolved),
protection_reason/evidence for KEEP/DEFER. preserve:true for legacy
compatibility. NORMALIZE accepted entries use class,interpretation,text.
Record adds split,family,variant,source,review_status,policy_id.
protection_input is only explicit caller metadata available to inference
in that subset; NEVER pass gold actions, spans or class to automatic
protection. Plain negative control zero targets. Exact output reconstructs
from nonoverlapping edits. All provisional. Review linguistic readings,
date/time inflection and dual-use abbreviation punctuation. In money
examples terminal dot is currently excluded from target (retained
as punctuation); review against existing dual-function dot policy.

## Validation and evaluation

    python scripts/validate_protection_dev.py

Optional --historical PATH repeat for additional historical JSONL
text corpora. Checks offsets, reconstruction, action/reason, explicit
locks, canonical text uniqueness, family isolation and exact surface
overlap. Initial authoring checked exact canonical text against
66 rows in three tracked historical files (includes repeated
rows across files). Local validator additionally checks generated
v0.1/v0.2. No full external exposure ledger or semantic deduplication.
No linguistic review or runtime test claim.

After annotation freeze, evaluate automatic protection separately
from caller locks: detection precision/recall, exact-copy success,
overlap-edit violations, false protection on normalizable targets,
normalizable span success, extra edits, DEFER coverage/reason accuracy
and exact sentence success. Mere copy of a normalizable target is
not correct. Mixed records require both preservation and normalization.
No threshold selection on previously inspected 52 examples.

## Decisions proposed for review

P01 profile-specific opaque-ID copy; user-approved Core DIGIT fallback
    for contextually recognized digit-only identifiers; no blanket shape rule.
P02 explicit caller lock immutable across all normalization paths.
P03 invalid values copy and report; no auto-repair.
P04 unsupported valid expression DEFER pending approved extension.
P05 underdetermined meaning DEFER unless context/policy permits reading.
P06 punctuation/whitespace exact copy; dual-use dot review.
P07 freeze reviewed supplement separately; do not touch independent TEST.
Existing compound DURATION and context-only HM/MS annotation issues
remain unresolved. Preserve historical gold and metrics.


## Core digit-only identifier fallback (user decision)

Standard Core need not implement IDENTIFIER to verbalize a digit-only
identifier. If its context supports a digit-sequence reading, classify
it operationally as DIGIT and use DIGIT_BY_DIGIT; GROUPED_DIGITS may
be used under the approved grouping policy. Preserve every digit,
including leading zeros, and order. No explicit read-aloud instruction
is necessary. Explicit copy requests or caller locks take precedence.
Quantity context continues to select CARDINAL. Ambiguous context
remains subject to evidence and abstention policies.

This is a scoped implementation mapping, not a new universal semantic
taxonomy. Standard Extension may classify the same expression as
IDENTIFIER with the same reading mode. Score Core class predictions
against Core labels, and full-taxonomy predictions separately.
Do not count a Core DIGIT reading of a contextually identified digit
sequence as a class error merely because the Extension label would
be IDENTIFIER. Conversely, an incorrect reading of a quantity as
digits remains an error.

Retain structural protection of mixed alphanumeric entities to prevent
partial edits. Whole-span composition of letters, digit sequences,
groups and symbols is deferred to Standard Extension. Explicit change
protection remains immutable. The strict reading profile remains
active; this does not authorize value-changing simplification.

Two provisional contrast controls revised: numeric_record_key-control
uses a confirmation-code context; numeric_inventory_key-control uses
an order-number context. Both retain DIGIT and DIGIT_BY_DIGIT gold
without an explicit read-aloud instruction. Paired copy-request guards
remain unchanged. Dataset counts and split membership unchanged.
Exact text duplicate check against tracked historical fixtures passed;
full local validation and linguistic review still pending. No runtime
or grammar changes.
