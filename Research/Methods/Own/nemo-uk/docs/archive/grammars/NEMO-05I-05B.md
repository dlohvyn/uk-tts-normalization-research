# NEMO-05I-05B — Clock TIME and explicit positional DURATION

Parent e0a749f: Archive-13-8.zip, 1076/1076 tests, 757/757 recorded
comparisons, 86/86 candidate checks; cached suite 43.313 s. Three-worker
cold compilation 131.490 s; six FARs total 429451808 bytes. Previous
two-worker revision 2399411 took 141.062 s; different source revisions,
so no controlled speedup claim. All six current FARs were cache misses.

## Scope

Sources: TIME.md §§1–6, DURATION.md §§2–5, TEMPORAL-FOUNDATIONS.md
§§4–6, approved 2026-12-11. Nonlegacy automatic TIME supports H24
HM/HMS with padded/unpadded hour, padded minute/second; H12 with
explicit registered AM/PM aliases, optional minute/second fields,
and word periods with explicit hour unit. AM uses до полудня, PM
пополудні; 12 AM/PM use ночі/дня per working examples. Provisional
linguistic readings, not independent gold. Preserve hour cycle,
nonzero components and explicit zeros. H24 0..23; H12 1..12;
minute/second 0..59. No 24:00, leap second, zone or fractional seconds.

Compact en-dash same-cycle ranges; repeated/shared H12 period
markers, repeated spoken period for shared marker. Preserve both
bounds, no ordering, inferred date, duration calculation or inserted
prepositions. Automatic colon formats retain TIME as provisional
baseline classification; do not infer HM/MS duration automatically.
Bare explicit hour/unit remains DURATION; contextual clock uses
of 14 год, 14-та година, and similar cases deferred.

Explicit DURATION HM/HMS/MS: leading canonical 0..999999999999,
or two-digit padding; subordinate two-digit 00..59. Same-format
compact ranges. No signs, grouping, inference of units, conversion
or carry. Optional positive-cost exact zero-omission alternatives
for isolated positional durations only, with at least one nonzero
retained or last unit when all zero. No implicit simplification.
No class/span hypotheses or natural clock readings yet. Legacy
unchanged. Dot at sentence-final a.m./p.m. dual-use still open.

## Verify

    python scripts/compile_profiles.py --jobs 3 --cache-dir .cache/regression
    python scripts/run_tests.py --cache-dir .cache/regression
    python scripts/temporal_format.py '2:30' --interpretation TIME
    python scripts/temporal_format.py '2:30' --interpretation HM
    python scripts/temporal_format.py '2:30' --interpretation MS
    python scripts/temporal_format.py '01:00:05' --interpretation HMS --simplify

Expected collection 1144 tests (1076 + 68). No independent TEST edits.
No new dependency. Local runtime verification pending. Next:
calendar periods/ranges and format-locale integration; later
contextual class selection and natural/compact clock alternatives.
