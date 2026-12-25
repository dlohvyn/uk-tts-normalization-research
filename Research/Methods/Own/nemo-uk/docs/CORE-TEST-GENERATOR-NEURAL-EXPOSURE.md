# TEST-04B3a — additional known generator and neural exposure

B2d v5 researcher-reported: 124 ledgers, 276346 exposure rows, all
89 historical artifacts accounted for, zero missing/unresolved/failures.
This closes historical inventory recovery, not global exposure coverage.

B3a reads 14 explicit data views in pinned generator ZIP (42211 row
occurrences, not unique), verifies archive digest; no code execution
from ZIP. Reconstructs B02's 4800 training fixtures from pinned neural
train_spans.py's fixture function only, seed 23 and 600 steps, verifies
original fixture_sha256. No torch import or training. Also adds OWN-01
and OWN-13 source probes and 1000 EXP-02 input rows. All read-only.

    python tests/test_core_test_generator_neural_exposure.py
    python scripts/export-generator-neural-exposure.py --dissertation-root /absolute/path/to/audio-research --neural-root /absolute/path/to/uk-multistage-tn --private-dir "$HOME/tn-test-private"

New exclusive exposure-export-v6, 7 synthetic tests expected. Requires
valid v5 and pinned Git objects. If any failure occurs, v6 may contain
partial ledgers without final manifest; do not use it for screening.
Preserve v5. Return aggregate stdout, no TEST contents.

Remaining B3b: historical scale payloads and membership artifacts
(dev10, scale20, scale50, scale100, repeat), numeral fixture experiments,
local later training/qualification and rejected candidates, NeMo and
rule baseline regression CSV/code inputs, aliases. Qualification archive
has logs/hash maps but not historical scale payloads. Recover or record
explicit unavailability before final audit. TN-OWN-14 exclusion reads
TEST reserve metadata only; no evidence of model inference on reserve
from that code. No TEST labels/text supplied to method development.

## B3a verified; B3b supplementary export

Researcher-reported v6: 324368 rows, 142 ledgers; added 48022 rows
(42211 generator, 4811 neural, 1000 rule-based), B02 4800 digest matched.
B3b reconstructs numeral demo/joint training rows by original digest
and probe views by pinned source/count, 19926 total, plus B03 36 inputs.
No fitting/model execution. Masked joint shares training fixture hash.
Optional --scale-dir (repeat per run) accepts only directories whose
manifest and split data hashes match the qualification ZIP, includes
all nonempty train/validation/dev splits. 20k repeat is byte-identical.
Optional --regression-csv explicitly selects known pre-TEST input CSV.
Do not supply reserved TEST or later TEST results. Missing scale payloads
and local sources remain explicit; do not interpret missing as clean.

    python tests/test_core_test_final_exposure.py
    python scripts/export-final-test-exposure.py --dissertation-root /absolute/path/to/audio-research --neural-root /absolute/path/to/uk-multistage-tn --private-dir "$HOME/tn-test-private"

Expected 6 unit tests; minimum 344330 rows and 148 ledgers if no optional
inputs. Exclusive v7; use --export-name exposure-export-v8 for a retry
or additional scale directories, retains v6 as base. Do not overwrite.
The historical numeral staging report also identifies 314637 external
rows (source digest c3368e195b601f909b50a6e5d0aa1ae98fc680146a9a89b8458adaed4c771563);
source payload is not included and no training approval was recorded.
Need custodian evidence for this, local uk15 candidates, qualification
pointers, other fixture sources and aliases. A diagnostic scan on known
coverage is not certification; no annotation release until gaps resolved
or evaluation scope/limitations explicitly approved. Local tests pending.

## B3b execution reported

v7 matches expected minimum: 344330 rows, 148 ledgers, 19962 added.
Four scale runs missing, no regression CSV supplied. Local unit-test
results not separately reported. Proceed with TEST-04C1 diagnostic
only, without clearing any missing categories.
