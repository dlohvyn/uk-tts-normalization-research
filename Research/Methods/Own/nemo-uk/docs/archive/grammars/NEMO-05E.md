# NEMO-05E — MONEY and MEASURE

## Architecture

Both classes are Pynini/OpenFst weighted transducers. Python reads TSV lexical
atoms and compiles the relations; no procedural string-replacement runtime.
The registry projects the default graph for raw classification and composes
its verbalization relation for sentence candidates. Shared quantity grammar
selects noun forms by the canonical integer agreement domain (one/few/many)
and final-triad gender; decimals and fractions select genitive singular.

Resources: measure_units.tsv (14 units), currencies.tsv (UAH/USD/EUR/PLN).
Ukrainian agreement reference: Unicode CLDR 48 unit grammar,
https://www.unicode.org/cldr/charts/48/grammar/uk.html ; Ukrainian language
textbook (Zabolotnyi, grade 6, 2023), https://uahistory.co/pidruchniki/zabolotnyi-ukrainian-language-6-class-2023/66.php .
Lexicon is manually selected and not a complete CLDR import.

## Reading policies

- MEASURE: signed cardinal, comma decimal or supported simple fraction followed
  by a known unit alias, adjacent or with horizontal whitespace. Reuses formal
  decimal and comma reading (cost 1) and fractional graphs. Unit noun is
  genitive singular for decimals/fractions. Case-sensitive aliases. Percent is
  treated as MEASURE. No general contextual declension or compound SI units.
- MONEY: signed cardinal or comma decimal (1–2 fractional digits); currency
  marker before/after as declared in TSV. Major and minor unit nouns agree
  separately. One fractional digit is scaled by ten; explicitly written zero
  minor amount is retained. No rounding, rate conversion or currency inference.
  The dollar sign is treated as USD by local policy. EUR uses neuter agreement
  and invariant noun. Currency subunit forms are explicit resources.
- All registered quantity aliases are recognized by a lexical guard. Invalid
  grouped amounts, mixed fractions with units and overprecision currency
  amounts are preserved where this guard matches. Valid expressions cost 1,
  protected expressions 1.5. This is not a general entity recognizer.
- Period decimals, compound units, mixed fractions, duplicate currency markers,
  contextual case, currency ambiguity, and unknown aliases are not resolved.
- New class behavior intentionally replaces previous 25% passthrough expectation.
  Earlier commits are retained; independent TEST data is unchanged.

## Extending classes

Add a class-specific graph factory, lexical resources and optional alternative
factory; register it in numeric_grammars.GRAMMARS, then add domain, collision,
sentence and candidate tests. Verify the alternative graph has the same input
domain and retains its deterministic reading as the unique zero-cost candidate.
Use generic safeguards only where classification overlap requires them.

Run python scripts/run_tests.py. Inspect normalization-results.csv,
candidate-results.jsonl and test-report.md. Runtime validation is required.
