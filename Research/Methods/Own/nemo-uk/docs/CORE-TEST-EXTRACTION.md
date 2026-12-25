# TEST-04B — pinned tracked-source extraction

TEST-04A tests 5/5 + 8/8 passed, researcher reported (no archive).
This batch exports a known subset, not an exhaustive exposure ledger.

From nemo-uk root, with both external Git clones available locally:

    python tests/test_core_test_exposure.py ExportTests
    python scripts/export-core-test-exposure.py --dissertation-root /absolute/path/to/dissertation-research --neural-root /absolute/path/to/neural-tn-multistage --private-dir "$HOME/tn-test-private"

No external repo modifications, no checkout, no network. Git objects at
the full revisions in CORE-TEST-EXTRACTION-PLAN.json must exist locally.
If not, fetch the relevant branch/history in that external clone.
Only explicit allowlisted files are opened. Two pinned NeMo context
generators run in a temporary directory; expected 334 and 210 rows.
Source fields: text, legacy original_text plus distinct raw_original_text,
development/validation raw_text, neural prediction source, or joined
original parts/surfaces. No normalized targets as source. All original
IDs, offsets-independent source text and available provenance retained.
Unique ledger row IDs are line:variant; source IDs separately retained.
No deduplication across ledgers (counts are not unique exposure texts).
No automatic source-group aliases inferred.

Output: new private exposure-export-v1/ directory with ledgers and
exposure-ledgers.json; no overwrite. Only aggregate stdout; on failures
the manifest records source paths/error types and the command exits 2.
The manifest is compatible with the TEST-04A audit. Do not run that
audit until we review extraction coverage and additional local sources.
Never upload the private directory, contents, IDs or reserved data.

Remaining TEST-04B work: extract missing historical local inputs,
qualification archives, code fixtures/regression inputs, later neural
training/experiment outputs and explicit provenance aliases. Add a
versioned external ledger import with hashes and source counts. No
annotation release or independent TEST inference is authorized.

## TEST-04B1 correction

Researcher-reported v1: 38/39 ledgers, 26829 exposure rows, 26168
source rows, one failed source. Based on role counts and pinned schema,
likely project/tn-arch-01/probes.jsonl (17 rows, input field, no ID).
New probe adapter uses original input and explicitly derived line IDs;
17-row check. Verify failure identity locally. Run with --export-name
exposure-export-v2 to preserve v1. Expected if this is the only failure:
39 ledgers, 26846 exposure rows, 26185 source rows, zero failed sources,
six declared missing categories. New test count 9. No TEST audit yet.

## B1 corrected export verified

Researcher reports all expected v2 counts, zero failures. Preserve v2;
see CORE-TEST-HISTORICAL-EXPOSURE.md for B2a survey. Export unit tests
not independently reported. No TEST audit authorized yet.
