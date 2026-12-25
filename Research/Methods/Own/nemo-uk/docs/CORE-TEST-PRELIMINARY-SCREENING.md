# TEST-04C1 — preliminary natural exposure diagnostic

## Input checkpoint

Researcher-reported v7: 344330 exposure rows in 148 ledgers.
B3b added 19926 numeral fixture/probe rows and 36 compound probes.
Historical inventory: 89/89 artifacts, 255282 artifact rows accounted
for (including repeated exposures). No missing or unresolved historical
inventory rows. This does not imply full project exposure coverage.

Outstanding: dev10, scale20 (repeat identical), scale50, scale100 payloads;
314637-row external LilNormalizer staging input; pre-TEST NeMo regression
CSV (zero rows supplied); other local neural/qualification/fixture inputs;
document/group aliases, short-template and semantic review. Preserve
these declared gaps. B3b execution succeeded; unit-test output not
separately reported.

## Run (custodian only)

From nemo-uk root:

    python tests/test_core_test_intake.py
    python tests/test_core_test_exposure.py ExposureTests
    python scripts/audit-core-test-exposure.py --reserve-dir /Volumes/External/research/audio-research/datasets/balanced-raw-corpus-v2.0 --intake "$HOME/tn-test-private/natural-intake.json" --ledgers "$HOME/tn-test-private/exposure-export-v7/exposure-ledgers.json" --output "$HOME/tn-test-private/exposure-audit-v7.json"

The diagnostic revalidates the existing 600-record intake against the
pinned reserve, validates each ledger digest/count and streams known
exposures against the selected excerpts. Preserve the intake, reserve and
all ledgers. Report only aggregate stdout, not private report contents,
matched IDs, text or hashes of individual TEST examples.

Expected status DIAGNOSTIC_ONLY_REVIEW_REQUIRED; sample_count 600,
ledger_count 148, exposure_rows 344330. Match counts are unknown until
execution. Reasons overlap; flagged_samples is the union. An unflagged
sample is not a certified independent sample. Exact/doc/group and
passage/shingle flags are review candidates, not automatic exclusions.
No inference, annotation, replacement, or model changes.

## Gate

TEST-04C1 is preliminary; the original exposure gate remains intact.
Resolve outstanding exposure sources or explicitly approve a revised
evaluation scope/limitations before certification, and adjudicate
potential conflicts locally. Masked-skeleton screening follows
independent annotation under the full protocol. A clean result against
v7 alone is insufficient for release. The next decision is based on the
aggregate findings and remaining source availability; do not tune
normalization methods using any TEST information.

## Researcher-reported C1 result

600 samples, 148 ledgers, 344330 exposure rows; 20 flagged, 580
unflagged; exact/document/group 0, passage 17, shingle 14.
Overlap: both 11, passage-only 6, shingle-only 3. Missing role
count 1, declared missing count 13. Diagnostic only, not clearance.

## Preliminary conflict review (D0)

    python tests/test_core_test_exposure.py ReviewTests
    python scripts/prepare-core-test-exposure-review.py --reserve-dir /Volumes/External/research/audio-research/datasets/balanced-raw-corpus-v2.0 --private-dir "$HOME/tn-test-private"

Reproduce C1 and verify report/manifest/intake bindings; retrieve
all matching rows locally, group identical evidence text per sample,
retain each occurrence and its provenance. Private exclusive-create
exposure-review-v7.json contains TEST text and must never be uploaded.
Only aggregate stdout may be shared. Five synthetic tests, execution
pending. No decision is automatic: all cases start PENDING. Custodian
reviews evidence and records CONFIRMED_EXPOSURE, INCIDENTAL_OVERLAP,
or UNRESOLVED with rationale. No replacement or release. Final D
requires closure of C2 or explicit revised evaluation scope first.

## D0 execution reported

20 review cases, 295 distinct evidence groups summed per case, 466
occurrences. By source Rada 17, UberText Social 2, UberText News 1;
roles historical_corpus 20, legacy 17 (overlap). All remain pending.
See CORE-TEST-COVERAGE-CLOSURE.md for consolidated remaining gaps and
conservative hold proposal. No changes to sample or release gate.
