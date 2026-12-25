# NEMO-05I-05C1 — Calendar periods and compact DATE ranges

Parent 1ed3c77, Archive-13-9.zip: 1144/1144 tests, 809/809 recorded
normalization comparisons, 91/91 expected candidate coverage checks,
45.173 s cached suite. Four-worker cold compilation: 103.619 s, six
cache misses, total 430121304 bytes. Six sentence FAR loads: 2.111 s
(sum of rounded report values). Earlier 3-worker source revision took
131.490 s, so cross-revision difference is not controlled speedup.
Four workers succeeded; aggregate peak RAM not measured.

## Scope

Source: approved DATE.md §§1–6, TEMPORAL-FOUNDATIONS.md §§4,7.
Nonlegacy automatic DATE and explicit uk-UA DATE support canonical
Roman/Arabic centuries 1..99 and millennia 1..9; nominative and explicit
locative full markers, abbreviated ст. defaults to nominative.
Roman graph reusable, canonical uppercase 1..3999 when requested;
not a semiotic class. Limits are engineering decisions, not approved
calendar limits. Decades 10..90 or 1000..9990 divisible by 10, -ті
suffix and роки; preserve short magnitude, no inferred century.
Marked academic years require consecutive Gregorian years 1000..9999;
short second suffix allowed only if it equals the next year's final
two digits, including century rollover. Finite validated pair domain
composed with the existing ordinal grammar; no enumeration of spoken
year pairs. Bare slash forms keep previous classification (ambiguity
remains unresolved). Academic-year reading is provisional.

Compact en-dash DATE ranges: shared textual month and optional year,
repeated textual/dotted day-month or full dates, including cross-year
bounds; year ranges with рр. and period ranges with shared markers.
Shared February year must be leap when either endpoint is 29. Repeated
full dates validated independently; missing years never inferred.
Shared/repeated date ranges use від ... до ... and neuter genitive
day numerals per DATE §5; year/period ranges use dash readings.
No ordering or duration calculation. Context with preexisting
prepositions remains unresolved; external від ... до ... continues
as two separate DATE spans. Protect recognized invalid or deferred
range/period shapes. Legacy unchanged. No independent TEST edits.

## Deferred to 05I-05C2

ISO year-first reading remains a known methodology conflict. Avoid
enumerating full date combinations or rebuilding the entire sentence
WFST for each input locale. Investigate bounded component reordering
and explicit format-locale routing, with separate tests. Contextual
DATE/FRACTION/DECIMAL/DURATION selection, weekday consistency,
abbreviation punctuation, and independent linguistic validation
remain open.

## Verify

    python scripts/compile_profiles.py --jobs 4 --cache-dir .cache/regression
    python scripts/run_tests.py --cache-dir .cache/regression
    python scripts/sentence_candidates.py '11–15 грудня 2026 року' --profile strict --show-tags
    python scripts/date_format.py '2018/19 навчальний рік' --format-locale uk-UA

Expected collection: 1201 tests (1144 + 57). Runtime verification
pending. No new dependencies. Next: 05I-05C2 locale and ISO ordering.
