# CORE-02 — Numeric magnitude, ordinal structure and explicit numeric locale

Validated parent d77d3ee, Archive-13-11.zip: 1276/1276 tests, 911/911
comparisons, 93/93 candidate coverage; full suite 103.162 s. Six worker
cold compile 110.865 s, six misses, 469348756 bytes total (see report).
Additional locale classifiers 59.280 s and explicit DATE graphs 21.060 s
during regression. Repeated unchanged runs should reuse these artifacts.
No controlled worker-count or warm-latency comparison.

## Scope and implementation decisions

Sources: approved CARDINAL.md, ORDINAL.md, DECIMAL.md §§2–5, RP-01.
Legacy grammars, numerical quantity domains, scale expansion bound and
independent TEST unchanged. Standalone nonlegacy CARDINAL extends to
15 digits (трильйон, not більйон). Explicit six-case/gender relation
available; automatic large values use nominative masculine defaults.
Large values do not yet acquire every morphology candidate or propagate
into quantity grammars. Exact scale expansion retains prior 12-digit limit.

Ordinal standalone nonlegacy: canonical/grouped Ukrainian suffixed
numbers up to 12 digits, exact magnitudes through billion, compositional
genitive coefficient words, multiword ordinals with final component
inflected, explicit digital-word compounds and repeated-suffix compact
ranges. Existing small defaults take precedence. Coefficients ending in
1 except 11 and standalone 1 deferred for compound word formation;
the linguistic forms and range reading style are provisional. No
contextual class inference for bare digits or Roman numerals, no
shared-suffix range inference. Explicit ordinal API accepts a requested
form, Roman domain 1..3999 and explicit same-form range graph.

English input-format selection (en-GB/en-US) adds standalone grouped
cardinals, dot decimals and validated English ordinal endings. Preserve
sign, exact digits and fractional width. Raw localized tags retain the
original surface; cardinal/decimal values canonicalized for existing
verbalizer, ordinal routed to an explicit masculine nominative output
until contextual form selection exists. No extra full verbalizer per
locale. Explicit English numeric surface has priority over a competing
default locale interpretation, e.g. 12.05 as DECIMAL rather than DATE.
Ambiguous malformed separators and selected recognized English
separator-bearing composite quantities are preserved, not reinterpreted
as Ukrainian amounts. Full localized MONEY/MEASURE/DURATION and scaled
numeric ranges remain deferred. Guard is not a general locale parser.
Legacy and default locale behavior retained.

No dependency additions or independent TEST tuning. Isolated tests
separate from sentence tests. Runtime verification pending.

## Verify

    python scripts/run_tests.py --target tests/test_core02_local.py --output-dir outputs/core02-local --cache-dir .cache/regression
    python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression
    python scripts/number_format.py '1,250th' --class ordinal --format-locale en-US
    python scripts/sentence_candidates.py '12.05' --format-locale en-US --cache-dir .cache/regression --show-tags

Next: ARCH-01 design and prototype class-specific candidate routing and
structured recognition hypotheses; audit remaining contextual and
linguistic gaps rather than claiming completed Standard Core accuracy.

## Coverage and regression gate

Expected collection: 1348 tests (1276 + 72 new). Updated 11 coverage
rows; provisional source-level counts: {"R":39,"P":141,"M":10,"C":2}.
English output readings remain out of scope. Other outstanding gaps
include decimal oblique morphology, ordinal locative variants, contextual
lexical/semantic ambiguity and localized composite quantities. This is
not a claim of complete Standard Core or independent evaluation.
The cached standalone cardinal relation is reused by explicit and locale
APIs. English numeric canonicalization and recognition are shared between
en-GB and en-US, whose numeric conventions are identical in this subset.
