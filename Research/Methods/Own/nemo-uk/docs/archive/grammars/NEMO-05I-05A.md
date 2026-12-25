# NEMO-05I-05A — DATE formats and explicit format locale

Parent 2399411: Archive-13-7.zip, 1026/1026 tests, 716/716 output
comparisons, 86/86 candidate checks, cached suite 31.707 s. Two-worker
cold compilation: 141.062 s wall, 228.951 s sum of task elapsed times.
All six artifacts created (no cache hits). This confirms parallel
overlap, not measured sequential speedup. Same-revision jobs=1 cold
reference not supplied. FAR size total ~428.6 MB (decimal).

## Scope

Sources: DATE.md §§1–6, TEMPORAL-FOUNDATIONS.md §§2–4, Baseline
v1.0. Nonlegacy automatic DATE adds dotted DMY with nonpadded
components and two-digit years 01..99, padded DM, padded MY,
Ukrainian textual day/month, month/year and full dates, month
abbreviations, marked four-digit years with р. or році.
Calendar month validity and Gregorian leap rules reused. Partial
29 February allowed. Short-year February 29 allowed for divisible-
by-four short years 04..96; 00 unresolved, no inferred century.
Markers and month names are provisional lexical resources from
approved Calendar Registry. No final gold claim.

Input format locale is separate from Ukrainian verbalization.
Explicit read_date(raw, format_locale=...) supports en-GB DMY slash
and day-first English month names, en-US MDY slash and month-first
names; both support month/year and validated English ordinal
suffixes. Unknown locale errors. Automatic sentence processing does
not infer MDY or DMY for three-field slash dates; two-field slash
fraction classification unchanged. Explicit Ukrainian DATE API also
permits рік/року; automatic bare year + those words still ambiguous
with DURATION, not resolved by this task.

Retain prior ISO-style year-first verbalization for compatibility:
methodology requires DMY-natural output, so this is a known gap
requiring component reordering. No new context inference, year
century expansion, weekday resolution, calendar periods, academic
years, date ranges or complete English input integration. Abbreviation
dot/sentence punctuation dual-use unresolved. Legacy unchanged.
Guards preserve recognized malformed date-like expressions rather
than partially normalizing month/day/year tokens. Padded DM may
conflict with decimal dot notation when input locale is unknown;
contextual class/format hypotheses remain future work.

## Verify

    python scripts/compile_profiles.py --jobs 2 --cache-dir .cache/regression
    python scripts/run_tests.py --cache-dir .cache/regression
    python scripts/date_format.py '03/04/2026' --format-locale en-GB
    python scripts/date_format.py '03/04/2026' --format-locale en-US

Expected 1076 tests (1026 + 50). No independent TEST edits.
Local runtime verification pending. Next: TIME/H12 and positional
DURATION explicit reading; then calendar periods and locale integration.
