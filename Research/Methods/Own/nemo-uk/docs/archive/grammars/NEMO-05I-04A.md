# NEMO-05I-04A — Monetary components and explicit units

Parent: a7a9b1f (PERF-05), validated by Archive-13-5.zip.
876/876 tests; 579/579 recorded output comparisons; 86 candidate records.
Suite 202.106 s vs 311.201 s at 3baf9d9.
Five new performance reports: STRICT memory/FAR graphs identical in size,
3,437,581 verbalizer states and 4,261,975 arcs. All 8 sampled STRICT
candidate lists (text and cost) agree across three configurations.
Uncached preparation 70.437 s, cached 0.807 s, uncached warm per-input
median range 0.351–1.550 ms. Cached STRICT peak process RSS 635.7 MB;
FAR total 124.5 MB (decimal). EXPAND cached 0.813 s, 772.1 MB RSS,
152.3 MB FAR total. Sample evidence only, not corpus throughput.

## Scope
Sources: approved MONEY specification §§1–6 and RP-01/RP-05/RP-06.
STRICT/SIMPLIFY/EXPAND retain existing four currencies (UAH/USD/EUR/PLN).
Add explicitly qualified US$ and selected full Ukrainian major-unit forms
in a separate strict lexical registry. Do not infer currency from bare
$ or ¥. Reuse the same aliases for integer/decimal/scaled/ranged/fractional
amounts. Fractions and mixed numbers use the existing formal FRACTION
graph plus genitive-singular major noun, no rounding or reduction.
Explicit minor-only UAH amounts use cardinal agreement.
Compatible UAH suffix-major and minor pair becomes one MONEY tag:
major canonical integer, minor canonical 0..99 or padded two digits.
The leading sign covers the whole pair. Preserve explicit zero components,
do not carry nonstandard amounts. Noncanonical recognized pairs, incompatible
cent/kopeck pairs and malformed recognized monetary quantities are protected.
Padding is interpreted as component notation (not DIGIT speech).
The new structures currently have the same reading in all nonlegacy profiles;
optional conjunction, natural readings, exact fraction-to-minor conversion,
zero-group omission for explicit pairs and full semantic attributes remain
future work. Abbreviation-final dot overlap remains unresolved.
Full-name aliases are provisional nominative/fractional forms, not a
contextual inflection engine. Legacy resource and grammar behavior unchanged.
GBP, JPY, KWD, locale separators, unresolved currency interpretations, and
contextual case are still open. The separate guard is not a general parser.

## Verify
    python scripts/run_tests.py
    python scripts/sentence_candidates.py '150 грн 25 коп.' --profile strict --show-tags
    python scripts/sentence_candidates.py '2½ грн' --profile strict --show-tags
    python scripts/sentence_candidates.py '150 грн 125 коп.' --profile strict --show-tags

Expected collection: 918 tests (876 + 44 new - 2 formerly deferred cases).
No independent TEST changes. Two formerly deferred strict fraction inputs
are now positive coverage. No runtime verification in authoring environment.
Repeat STRICT cold and cached benchmark when assessing cumulative complexity.
Next: NEMO-05I-04B explicit fractional and multi-unit DURATION, then MEASURE.
