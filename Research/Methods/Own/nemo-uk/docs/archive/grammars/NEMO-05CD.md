# NEMO-05C/D — ORDINAL and FRACTION

Normative reference: Ukrainian Orthography (official edition 2026), §§106–107,
printed p.119, https://mon.gov.ua/static-objects/mon/sites/1/zagalna%20serednya/Pravopys.2019/ukrayinskii-pravopis-oficiine-vidannia-2026.pdf .
Suffix abbreviation policy: https://www.uaredactor.com.ua/koly-i-yak-naroshhuvaty-chysla/ .

## ORDINAL

- Explicit ordinal_graph(form): canonical 1..9999; hard/soft adjective endings;
  compound forms inflect only their final component.
- Sentence domain: positive canonical integers with matching Ukrainian
  abbreviated suffix, separated by ASCII hyphen, U+2010 or U+2011.
  No automatic conversion of bare numbers, Roman numerals, dates or ranges.
- Lexical atoms cover units, teens, exact tens, hundreds and thousands.
  Larger exact magnitude compounds and grouped numerals are deferred.
- Resource order defines the zero-cost default for ambiguous suffixes;
  other compatible forms cost 1. E.g. 5-й can be п’ятий or п’ятій.
- Abbreviations such as 2-х may denote an ordinal or nonstandard cardinal;
  this classifier selects ORDINAL, without contextual disambiguation.

## FRACTION

- Canonical ungrouped numerator 0..999999999999; denominator 2..9999.
- ASCII slash, fraction slash U+2044, and standard vulgar fraction glyphs
  (explicit Unicode mapping). Attached +/-/minus accepted.
- Numerator feminine nominative cardinal; denominator feminine singular
  ordinal for one-ending numerator (excluding 11), genitive plural otherwise.
  No reduction of fractions or conversion to decimals.
- Mixed fractions and spaced slash expressions are protected, not normalized.
- Contextual declension and alternate noun readings (половина, третина, чверть)
  deferred; slash expressions may also denote dates, ratios or identifiers.
- Standalone ambiguous slash pairs are interpreted as fractions.
- Regression expectation for 3/4 intentionally changes from passthrough.
  Previous commit e752e18 preserves validated A/B implementation.
- Runtime validation required. No independent TEST corpus changes.

Run python scripts/run_tests.py and inspect the existing CSV and JSONL reports.
