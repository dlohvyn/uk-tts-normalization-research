# OPT-11 — Native optimization integration (candidate v1.1.0)

Profiles: h1 (backward-compatible API default, no optimizations),
h2d (masked projection, instance-local 128-entry surface cache,
single classifier lattice, sentence-only pooling), h2e (h2d plus
equal-length candidate packing). Recommend explicit h2e for optimized
hybrid usage; h2d remains an alternative. No routing policy change.
Existing mode, strategy flags and protection contracts remain explicit.
Optimized profiles require hybrid mode and built-in local providers.
No global monkey patch in normal runtime. Caches scoped to sequential
runtime instance. Model initialization remains lazy. Candidate scoring
observer optional for diagnostics, not used in normal execution.
No package version bump until release qualification.

Only hypothesis_analysis.py in NeMo overlay changes (already graph
fingerprint-excluded); compiled grammar sources unchanged.
Historical benchmark branch and v1.0.0 tag untouched. Historical
freeze guard deliberately rejects this new runtime. New integration
validation must use version-specific identity and saved OPT-10 artifacts.
Native API code implemented, local qualification pending. Do not tag
v1.1.0 before regression and equivalence checks.

## Local qualification (OPT-11B)

Switch to research/nemo-opt-11-integration, existing environment.
Install runtime editable without changing resolved dependencies if
needed (uv pip install --no-deps -e runtime). Run guarded overlay
sync (only hypothesis_analysis.py; verifies original H1 overlay
or already matching current tree). Then in fresh Python process:

    python scripts/validate_opt11.py --sync-overlay
    python tests/test_opt11.py
    python scripts/validate_opt11.py

Validator uses existing opt10-01 aggregate + block01 worker artifacts,
frozen H1 manifest/output, same environment/head/graph fingerprint.
Native H1, H2d, H2e in separate processes. Exact decision, rank,
analysis, semantic score and text checks against each saved reference;
same logical candidate scores within 0.001; 185 additional timed
calls with same masked rows/forward batches scaled to one repeat,
zero provider errors/fallbacks. Source hashes and current installed
tree hashes checked. No TEST. Five native unit tests. This is
integration smoke/equivalence, not a new controlled performance study.
Broader Core/protection regression and extension-independent stress
qualification remain before release. No local execution by editor.

## Researcher-reported native qualification

OPT11_DEV_EQUIVALENT, 185 records each of h1/h2d/h2e.
All output, rank, decision, initial/final analysis and semantic
score/call mismatches zero; 20 score pairs each; all three
PLL deviations exactly zero versus corresponding OPT-10 worker
(not necessarily H1 vs H2e). All workload checks passed.
Reference artifact SHA256:
h1 9b43a4a78f4a6e80b14af6e1855cbf7d1cfed98097d72153658656558a05cb4f
h2d 679c8867304b498b7156f3df6c12d4911e2bfc0eb630b77944e65b6f47064cfd
h2e 752d1033663c9f304170e0ca650aa1f19256a9b7f1507e1caddf111940bb073c

| Profile | Mean ms | Median ms | P95 ms | Service records/s | Masked rows | Forward batches |
|---|---:|---:|---:|---:|---:|---:|
| h1 | 9.713799 | 3.151708 | 36.530583 | 102.946335 | 190 | 31 |
| h2d | 7.031159 | 2.146583 | 18.925333 | 142.224072 | 190 | 31 |
| h2e | 6.468416 | 2.162458 | 17.651541 | 154.597366 | 190 | 27 |

H2e native smoke mean -33.41%, p95 -51.68%, vs h1.
H2e packing zero fallbacks, six groups (four packed, two no gain)
across validation and timed pass. Native checks complete on CAL.
Not an independent controlled performance experiment; OPT-10
remains primary. Raw local artifacts and five-test count not
independently inspected. No changes to runtime sources in this
documentation step. OPT-12 release regression remains pending.
