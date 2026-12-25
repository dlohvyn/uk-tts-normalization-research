# TEST-04A — natural exposure screening (local only)

Status: diagnostic implementation; no TEST audit or release yet.

Expanded inventory: tracked candidates plus historical manifest usage_inputs
(path, record count, digest, scope). Historical checks are not new evidence.
The separate repositories remain read-only sources. Never read TEST in an
agent session or export TEST examples into any exposure ledger.

## Private ledger contract

Copy `docs/CORE-TEST-LEDGERS.template.json` to the private intake directory
as `exposure-ledgers.json`. The list starts intentionally empty. Each ledger
entry requires id, role, path (relative inside the private directory),
records (positive count), sha256 (byte hash), provenance (pinned source
revision/path/hash and extraction procedure; for local artifacts record
their identity). Roles: canonical_dev, legacy, historical_corpus, nemo,
rule_based, neural, later_local. Record explicit missing sources in missing.
A role is not proof that all sources in it have been collected.

Each ledger is UTF-8 JSONL of original exposed inputs only, one row per
unique ID in that ledger:
`{"id":"example-id","text":"original exposed input","document_id":"optional","split_group_id":"optional","document_aliases":[],"group_aliases":[]}`
Document/group IDs must use the same namespace as reserve IDs or explicitly
mapped aliases. Omit unknown IDs, do not fabricate them. Preserve all
source provenance and record counts; do not infer exposure from model
predictions. Export adapters and exhaustive extraction remain TEST-04B.
Do not include independent TEST reserve data. Track omitted or unavailable
sources, including source archives and untracked training files.

## Local commands (from nemo-uk root)

    python tests/test_core_test_intake.py
    python tests/test_core_test_exposure.py
    python scripts/audit-core-test-exposure.py --reserve-dir /absolute/path/to/dissertation-research/datasets/balanced-raw-corpus-v2.0 --intake "$HOME/tn-test-private/natural-intake.json" --ledgers "$HOME/tn-test-private/exposure-ledgers.json" --output "$HOME/tn-test-private/exposure-audit-v1.json"

The last command requires a private ledger manifest; do not run with an
empty manifest expecting clearance. The audit reuses read-only intake
verification, streams exposed rows against an index of 600 selected
samples, checks exact NFC/casefold/whitespace, document/group and aliases,
12 contiguous whitespace tokens and 5-token set containment
(shared/minimum set size >= 85%, minimum four shared). This tokenization
is a defined diagnostic choice, not asserted identical to the historical
corpus helper. The report is private, exclusive-create with mode 0600,
and contains IDs/reasons but no raw text. Stdout is aggregate only.
Never send the private report or TEST IDs to development chat.

## Gates

No automatic exclusion or replacement; no model inference. Unflagged is
not certified. Short-passage/semantic and masked-skeleton review remain
pending (latter after independent annotations). Prioritize completing
source-specific extraction, provenance aliases, and local integrity checks.
After all coverage is documented, custodian adjudicates matches before
annotation release; no automatic approval even with zero matches.

## TEST-04B1 tracked export

See CORE-TEST-EXTRACTION.md. The pinned exporter supplies a partial
private ledger manifest; do not interpret its role coverage as clearance.
