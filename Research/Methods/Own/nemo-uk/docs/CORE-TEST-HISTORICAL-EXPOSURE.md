# TEST-04B2a — historical exposure availability

B1 corrected v2 export: 39 ledgers, 26846 exposure rows, 26185 source
rows, zero extraction failures, six declared missing categories
(researcher reported). Preserve v1/v2 and natural intake. Nine export
unit tests not separately reported.

Survey all 89 historical usage artifacts (88 distinct SHA256 identities;
255282 source rows including duplicates) recorded in the v2 reserve
manifest, copied to CORE-TEST-EXPOSURE-INVENTORY.json. This is not the
complete exposure universe.

    python tests/test_core_test_exposure.py SurveyTests
    python scripts/survey-core-test-exposure.py --dissertation-root /absolute/path/to/audio-research --private-dir "$HOME/tn-test-private"

Optional --legacy-root if text-normalization-dataset is not a sibling
directory of audio-research. Missing legacy root is reported as missing
artifacts, not a fatal error. No checkout, network, file changes to
external repositories, or TEST content access.

Validate v2 ledger hashes/counts; credit matching source digest/count,
even if the original file moved. Otherwise verify historical file byte
hash and record count before classifying schema types. Unknown schema
does not imply no text; review adapters, including ID-only logs that
require joins to silver sources. No automatic alias inference.
Only fixed known field names, types and aggregate counts on stdout.
Private report historical-inventory-survey-v1.json stores artifact paths,
hashes and schema counts, not any raw text or record identifiers.
Exclusive-create; do not overwrite. Report only aggregate stdout first.
For missing/mismatched artifacts, consult local archives; never substitute
different bytes without documenting source identity and provenance.

Next B2b: implement adapters for observed schemas and merge verified
supplementary ledgers into a new version, then address regression fixtures,
qualification archives, later training and local exposures. Audit and
annotation release remain blocked; no TEST inference.

## B2a local result; B2b direct extraction

Researcher: 7/8 survey tests (macOS /var symlink assertion only),
89 artifacts: 4 covered (5782 rows), 50 verified (246418), 35
missing (3082). Correct expected path with resolve(); preserve survey.
235466 rows have direct text/original_text fields; 10952 need
metadata/source joins. Counts are artifact rows, not unique inputs.

    python tests/test_core_test_exposure.py SurveyTests
    python tests/test_core_test_historical.py HistoricalTests
    python scripts/export-historical-test-exposure.py --dissertation-root /absolute/path/to/audio-research --private-dir "$HOME/tn-test-private"

Optional --legacy-root must match survey. Revalidate base and survey
hash bindings, historical file hashes and counts. Copy v2 ledgers into
new private exposure-export-v3 (exclusive, no overwrite). Stream direct
original_text/raw_original_text/text fields only, keep distinct variants
and known top-level IDs. Count metadata-only rows separately; expose
only allowlisted field paths/types and aggregate counts. No inference
or joins guessed. Do not credit partial source digests as full source
coverage; covered_source_records/unresolved_source_records explicit.
No clearing prior missing categories. Local verification pending.
Next resolve metadata-only records by schema and ID joins, then other
exposure sources. Do not rerun survey or run TEST audit yet.

## B2b verified export; B2c scoped reconciliation

Researcher reports v3: 45 ledgers, 262312 exposure rows, 50 historical
artifacts processed, 235466 direct source rows, 10952 unresolved, zero
failures. Unit tests not separately reported. Preserve prior exports.
B2c processes manual review (2171 nested record.original_text) and
validation log (2532 sample_id references) only. Revalidate pinned
source hashes/counts and v3 ledger bytes. Join only the two documented
same-run silver files by exact sample_id, require unique text/document/
group tuple; conflicts and unmatched stay unresolved. Joined texts
are duplicates of known silver exposures, not new unique examples.
Do not join other legacy IDs globally. No changes to existing files.

    python tests/test_core_test_historical.py ReconcileTests
    python scripts/reconcile-historical-test-exposure.py --dissertation-root /absolute/path/to/audio-research --private-dir "$HOME/tn-test-private"

New exclusive v4 export; 8 tests expected. If all 4703 rows resolve
and one text per row, total 267015 exposure rows, 6249 historical
unresolved. These are expectations, not measured. Preserve missing
categories, no release. Next B2d: remaining 6249 reference-only rows,
35 missing artifacts, regression/qualification/later neural exposures.

## B2c verified; B2d historical recovery

Researcher reports v4: 47 ledgers, 267015 exposure rows, all 2171
manual and 2532 silver log references resolved; 6249 remaining.
Original dissertation build-balanced-raw-corpus.py usage() explicitly
recognizes orig_text, and historical_dev_inputs uses 446b9f6.
B2d reads only previously unresolved rows from verified artifacts,
extracts orig_text if present, and attempts recovery of missing DEV
paths from two pinned Git revisions; exact expected digest and count
required. No arbitrary global ID joins, no source inference. Existing
ledgers retained. Report remaining unknown formats and missing paths.

    python tests/test_core_test_historical.py RecoveryTests
    python scripts/recover-historical-test-exposure.py --dissertation-root /absolute/path/to/audio-research --private-dir "$HOME/tn-test-private"

New exclusive v5 export; eight synthetic tests expected. No measured
recovery count yet. No TEST access or release; later training and
regression exposure still pending. Keep v1-v4 unchanged.

## B2d verified

Researcher reports 35 recovered Git artifacts (3082 rows), 6249
orig_text rows recovered, zero missing/unresolved/failures. v5 has
124 ledgers and 276346 exposure rows. Historical inventory complete;
see CORE-TEST-GENERATOR-NEURAL-EXPOSURE.md for remaining exposure.
