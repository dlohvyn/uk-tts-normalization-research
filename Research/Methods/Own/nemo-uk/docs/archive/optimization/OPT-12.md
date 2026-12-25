# OPT-12 — Optimized Standard Core research release

Status: OPT-11 CAL integration passed; release gate pending.
v1.1.0 is a repository research version, not independent linguistic
certification or production acceptance. Preserve v1.0.0 tag and
release branch; do not change grammar coverage or TEST custody.
Runtime package distribution version remains 0.1.0 for this gate
to preserve the environment identity; repository tag is distinct.

## OPT-12A: release regression

Run on research/nemo-opt-11-integration after successful OPT-11:

    python scripts/validate_opt12_stress.py
    python scripts/run_tests.py --cache-dir .cache/regression --output-dir outputs/opt12-regression-v1

Use a new output directory on any repeated regression run to preserve
existing reports. The stress experiment uses 22 hand-authored API
probes (not linguistic gold), two passes per profile, fresh process
for each native profile, same pinned environment as OPT-11.
Coverage: empty/whitespace, repeated surfaces and changed offsets,
locale switching, temporal/numeric cases, opaque structures, caller
locks including partial and Unicode offsets, longer input, three
invalid input contracts. Verify reconstruction for protected requests,
exact initial/final analyses, decisions, semantic scores and outputs
against H1; compare PLL scores within original tolerance if invoked.
No TEST or reference annotation read. Not an exhaustive fuzz campaign.
If stress reveals pre-existing failure, classify it explicitly rather
than silently remove a case or loosen equivalence. Full pytest report
must be reviewed for failures, errors, skips and any legacy test
incompatibilities. No independent execution by repository editor.

## OPT-12B: freeze after gate

Record regression and stress outcomes; resolve blockers or document
explicit scope. Then create release/v1.1.0 at exact qualified source
commit, provide annotated tag command (connector has no tag creation).
No change to native H1 default; explicit h2e recommended optimized
profile, h2d alternative. Preserve local model, semantic head, graph
and experiment artifacts separately; Git does not freeze local data.
Standard Extension work starts on a separate development branch.

## OPT-12A outcome

Verified supplied archive: full 1891/1891 pytest pass, no errors/skips;
977 normalization CSV assertions, 94 candidate checks passed.
Stress 22 cases x 2 passes x 3 profiles, all fingerprints identical,
invalid rejection 3/3 per profile. Zero PLL pairs in stress; no
numerical coverage claimed. Native/stress runtime and overlay
identity identical, OPT-10 worker reference hashes match.
Release gate satisfied within research scope; see RELEASE-v1.1.0.md.

## OPT-12B freeze

Create release/v1.1.0 from documentation-only release commit.
Tag locally at that exact commit because GitLab connector exposes no
tag write. Tag confirmation pending. Original source and tests
unchanged from 534dafa. No package-version change or merge to main.
