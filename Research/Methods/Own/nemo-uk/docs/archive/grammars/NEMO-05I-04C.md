# NEMO-05I-04C / PERF-07 — Measurement units and parallel preparation

Validated parent 96252a1 (Archive-13-6.zip): 961/961 tests, 654/654
recorded comparisons, 86/86 candidate checks, cached suite 31.345 s.
Six sentence FAR loads total 1.901 s. Only cached run supplied; no
controlled PERF-06 cold/warm comparison. Native legacy and isolated
grammar tests still compile independently.

## MEASURE scope

Source: approved MEASURE.md §§3–9. Add 40 registered unit entries to
the existing 14. Includes speed, electrical units, pressure, energy,
digital information, nonmetric units, per mille, angle and additional
powers. Strict integer relation factors common cardinal agreement
before the unit lexicon; fractional relation likewise factored.
Legacy registry and graph unchanged. Selected simple full names
accepted; no automatic prefix Cartesian product, unit conversion,
case folding or arbitrary compound-unit parser.
Five canonical compatible integer pairs, subordinate bounds enforced.
Initial sign applies to aggregate. Adjacent compatible unit groups
are a provisional structural heuristic; contextual selection remains
open. Independent incompatible quantities remain separate unless an
explicit range connector binds them. Protect selected overflow,
reversed, fractional and internally signed pairs. Compact shared/repeated
unit ranges for original and selected additional units; noninteger
ranges limited to kg/m/l/kph/m2/percent. Preserve existing strict
decimal conjunction convention rather than changing validated output.
Existing scaled quantity grammar covers original registry only.
No context-based natural readings, arbitrary signed ranges, scale
expansion for measures, complete aliases or independent TEST edits.
Two formerly deferred strict tests promoted to positives.

## PERF-07

compile_profiles.py schedules distinct raw classifier and candidate
verbalizer FAR keys across spawned processes. Classifier shared by
strict/simplify/expand generated once. Sequential default jobs=1
reuses in-process primitive caches; jobs=2 is recommended starting
point for comparison, not a measured optimum. Separate workers repeat
some shared compilation; speedup is not guaranteed. Does not parallelize
a single OpenFst optimize call or runtime inference. Prior cold builds
peaked above 3 GB process RSS; avoid unbounded workers. No concurrent
modification of grammar files. Use separate fresh directories for a
controlled cold comparison; same profiles, hardware and revision.
Each task uses existing atomic content-addressed FAR export. Report
wall time, per-task seconds, process IDs, graph states, artifact sizes
and cache-hit indicators. No claim of actual speedup until local runs.

    python scripts/compile_profiles.py --profiles strict expand simplify legacy --jobs 2 --cache-dir .cache/regression
    python scripts/run_tests.py --cache-dir .cache/regression

Optional controlled comparison with new empty directories:
    python scripts/compile_profiles.py --jobs 1 --cache-dir .cache/perf07-j1 --output outputs/compile-j1.json
    python scripts/compile_profiles.py --jobs 2 --cache-dir .cache/perf07-j2 --output outputs/compile-j2.json

Do not compare cache-hit with cache-miss timings. Plan unit test only;
real multiprocessing and grammar runtime need validation on target Mac.
Next: temporal/input-locale grammar batch; revisit remaining coverage
and larger cardinal domains after performance evidence.
