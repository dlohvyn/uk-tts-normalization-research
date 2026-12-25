# TEST-04C2 — coverage closure decision register

## D0 checkpoint (researcher-reported)

v7: 20 review cases, 295 distinct evidence groups per case summed,
466 matching ledger occurrences. By source: Rada 17, UberText Social 2,
UberText News 1; other sources zero. All 20 match historical corpus,
17 legacy (overlapping roles). No exact/document/group flags; 11 both
passage/shingle, 6 passage only, 3 shingle only. These are diagnostic
flags, not confirmed contamination. No local unit-test output reported.

## Consolidated gaps (not 13 independent missing datasets)

The v7 manifest retains append-only missing strings from prior stages.
Do not edit that manifest, treat its count as independent artifacts, or
claim that historical inventory completion implies global completeness.

| ID | Requirement | Evidence / closure action |
|---|---|---|
| C2-01 | Original historical usage inventory | 89/89 artifacts, 255282 artifact rows accounted for; closed for that specific inventory. |
| C2-02 | Historical scale runs | dev10, scale20, scale50, scale100 payloads not supplied. Repeat20 hash map identical to scale20. Recover via B3b --scale-dir, or document verified unavailability and affected method scope. |
| C2-03 | External LilNormalizer staging source | 314637 input rows, SHA256 c3368e195b601f909b50a6e5d0aa1ae98fc680146a9a89b8458adaed4c771563, zero approved training rows in historical staging. Determine actual use and recover exact payload if possible; no assumption of non-exposure. |
| C2-04 | NeMo regression CSV and code fixtures | No pre-TEST CSV supplied. B3b --regression-csv accepts explicitly identified pre-TEST run. Inventory all other code fixture inputs and prior runs. |
| C2-05 | Local neural training, qualification, rejected and legacy inputs | Confirm exact frozen method/checkpoint inputs; later uk15 candidates, OWN-14 excerpts, other local and legacy regression/experiment inputs not proven complete. later_local role absent. |
| C2-06 | Provenance aliases and short/semantic overlaps | Review missing aliases and cross-source grouping; no document/group hits alone do not prove absence. Short-template/semantic review remains open. |
| C2-07 | Post-annotation masked skeleton screening | Deferred until independent draft annotations exist; must precede final TEST certification. Not claim completed by natural text screening. |

Strict path: recover outstanding exposure data or demonstrate with
specific provenance why it is outside the declared exposure universe.
Then repeat screening with immutable updated ledgers; review remaining
flags, select replacements only under the existing source/order policy.
This preserves the full protocol. No inference or annotation release yet.

Alternative requires explicit researcher approval of a revised evaluation
scope, a method-by-method exposure statement and documented limitations.
A bounded observed-exposure evaluation is not a fully independently
certified dissertation-wide TEST. Missing training inputs for an
evaluated method cannot be described as screened. No gate is cleared
merely by accepting a numerical coverage rate.

## Preliminary conflict decision proposal

Option A: review each flagged case privately and classify confirmed,
incidental, or unresolved with rationale. Option B (recommended to
reduce workload): conservatively hold all 20 flagged samples without
claiming confirmed contamination; no semantic judgment inferred.
The proposal is NOT a decision or authorization. It would require 17
Rada, 2 UberText Social, 1 UberText News replacements to retain
100/source. Preserve original sample and report; replacements follow
predeclared rank and document/group constraints, not target density or
model outputs. Screen replacements and record any attrition. Reconsider
the counts after the final exposure scan; do not replace now.

## Researcher decision requested

Confirm whether conservative hold or individual adjudication is desired.
Confirm whether the four scale datasets and pre-TEST regression output
can be recovered; determine availability of pinned external staging
and local neural exposure inputs. Do not transmit raw TEST, row IDs,
private review or raw source corpora to this conversation. Aggregate
availability and method-scope information only. No runtime changes,
automatic exclusions, replacements, release, annotation, or inference.

## Researcher choice

Individual adjudication preferred. Discuss decision rubric and outcomes,
not raw private TEST excerpts or evidence in method-development chat.
Inspect cases locally; preserve original review and record decisions in
a separate register. Historical scale dataset availability unknown.
Use read-only find-historical-scale-runs.py with explicit research roots.
It identifies manifest hashes and checks split payload hashes using the
existing B3b adapter. No regeneration or TEST scan; absence is limited
to searched directories. One synthetic test added; local run pending.

## C2-02 partial closure — dev10 identity verified

Researcher supplied data.zip containing four baseline DEV JSONL files.
All four SHA256 values match pinned dissertation-research revision
5c440b896050c1d8c5ff24cdd0d162d2636644dd; these are already in v7.
The synthetic preserve file (10000 rows) has SHA256
462aa7c2fe4915631481820146a97b663e6add845ec4f6cfda0abc0ec58ba5fe,
and data/synthetic/manifest.json has SHA256
8e4513d4e28f3d561f29657a0b322632f3730f2e573847a0bae88c401335ef59.
Both exactly match dev10-files-sha256.json within the pinned
GEN-24-25 qualification ZIP (26abce0b34668f9547314ed1c98b6a23fa52fc61891584fb87bb0156079a92dc).
Hence dev10 text payload already covered by identity; no duplicate
import or regeneration needed. Index/membership artifacts not supplied;
lineage/alias review remains open. The old v7 missing list is immutable.
Remaining scale payloads: scale20, scale50, scale100 (170000 row
occurrences; repeat20 identical). Not located, not proven unavailable.
No additional ledger rows; no TEST release or runtime changes.

## Deferred individual review

Researcher reports that many reviewed records contain HTML or other
formats and prefers to skip individual adjudication for now. This is a
deferral, not a contamination decision or exclusion authorization.
Keep all 20 flags pending; no changes to the original 600-record intake,
review evidence or exposure ledgers. Distinguish input suitability and
markup preprocessing from exposure adjudication. Determine locally
whether markup occurs in TEST inputs or historical evidence before
any suitability decision. Do not silently strip or replace raw inputs;
any common preprocessing must be frozen and preserve coordinate mapping.
Continue C2 exposure coverage work or DEV-only evaluation preparation.
Certification, independent annotation release and TEST inference remain
blocked under the existing protocol.
