# Implementation contract

Status: v0.6.0 snapshot, not a new methodology. Source of truth for linguistic requirements: approved TN Methodological Baseline v1.0 and class specs; source of truth for implemented behavior: code and tests.

## Scope and API

Core labels: CARDINAL, ORDINAL, DECIMAL, FRACTION, DIGIT, MONEY, MEASURE, DATE, TIME, DURATION, ABBREVIATION, LETTERS, SYMBOL. PLAIN/PUNCT are not registered Core rules. General Extension entities are not Core; some are protected, not normalized. Input locales uk-UA/en-GB/en-US; Ukrainian output. No translation, TTS, phonemization or language segmentation here.

`rule_based.core.core_normalizer(locale='uk-UA', *, units_path=None, lexical_directory=None, latin_names='en-GB', initialism_mode=None, symbols_path=None, symbol_mode='READ_SYMBOL', punctuation_policy='preserve_terminal')` constructs the protected candidate/greedy profile. Default global grammar and disambiguation passes are off. Legacy `Normalizer` and other strategies are retained for experiments; Core rules depend on original match context and are not intended for live ordered rewriting.

## Flow and invariants

1. Compile registry once per normalizer configuration. `RuleSpec(id, semiotic_class, priority, pattern, parse, render, contextual_render=None)`. Pattern takes locale and unit registry; parser takes original regex match, locale, units; parsed value exposes `attributes()`; renderer returns str. Unique class-prefixed IDs, nonempty matches, stable descending priority.
2. Discover matches against the unchanged input (`execution/candidates.py`, per-rule `finditer`; not exhaustive overlapping matches within one rule). Build recognition envelopes and hard regions (`core.py`, `context/guards.py`). Guards can reject exact or partial spans; do not bypass them globally to add a format.
3. Filter boundary/envelope/context constraints; prevalidate eligible candidates; select non-overlapping spans (`execution/selection.py`, `selection_strategies.py`). Some class-local parsers already compose a reading before selection; detection/classification/realization are conceptual responsibilities, not three fully isolated global passes.
4. Realize selected candidates; apply terminal dot policy (`punctuation.py`); reconstruct once in source order. `ValueError` for unsupported semantic input yields unresolved; configuration errors must not be hidden as user-input errors.
5. Return `Result(text, trace)` / `CandidateReport(result, decisions)`. Trace: start/end, original, replacement, rule_id, status, reason, attributes. Require `0 <= start < end <= len(source)`, non-overlap, `source[start:end] == original`, unresolved replacement equals original, and reconstruction matches output. Class is rule-ID prefix when known; unresolved envelope may have `rule_id=None`. No trace does not imply PLAIN.

## Ownership map

| Responsibility | Files |
|---|---|
| Core profile, envelopes, priorities | `core.py`, `engine.py`, `registry.py`, `rule_contracts.py` |
| CARDINAL/DECIMAL | `rules/core_numeric.py`, `parsing/numeric.py`, `verbalization/{cardinal,decimal}.py`, `numeric_context.json` |
| ORDINAL/FRACTION/DIGIT | `rules/{ordinal,fraction,digit}.py`, `parsing/{fraction,digit}.py`, `fraction_patterns.py`, `verbalization/` |
| MONEY/MEASURE | `rules/{money,core_measure,quantity_common}.py`, `parsing/quantities.py`, `verbalization/quantity.py`, `currencies.json`, `core_units.json`, noun resources |
| DATE | `rules/date.py`, `parsing/date.py`, `verbalization/date.py`, `calendar.json` |
| TIME/DURATION | `rules/temporal.py`, `parsing/temporal.py`, `verbalization/temporal.py`, `temporal.json` |
| ABBREVIATION/LETTERS | `rules/lexical.py`, `abbreviations.json`, `initialisms.json`, `alphabet_names.json` |
| SYMBOL | `rules/symbol.py`, `symbols.json` |
| Grammar/context | `rules/local_context.py`, `context/`, morphology/noun/cue resources |

JSON resources are under `rule_based/resources/`. Prefer adding resource entries and reusable grammatical functions. If new semantics require new code, add a class-local parser/renderer or shared abstraction only when justified. Ensure custom resource configurations still work.

## Cross-class boundaries

- Quantity with currency/unit belongs to MONEY/MEASURE/DURATION, not separate number and symbol. Date/time and fractions have contextual conflicts; locale alone is insufficient. Preserve ambiguous structures rather than force a class.
- Initialisms/acronyms belong to LETTERS; personal initials and graphic abbreviations belong to ABBREVIATION. SYMBOL is a standalone semantic sign, not ordinary punctuation or an internal component of another entity.
- Explicit reference signs and independent numeric values may be separate spans. Compact forms, arbitrary equations and identifiers remain partly deferred. Inspect `_CoreScanner` and guard exceptions before altering a rule.
- Consumed abbreviation dot belongs to the canonical span; restore its sentence function under `preserve_terminal`. This is heuristic; preserve `legacy` behavior for replay.

## Performance and limits

Use request-scoped structural facts (`core.py`, ContextVar reset in finally), exact local cue matching (`context/suffix.py`), interval indexing. Do not truncate context arbitrarily or cache documents across calls. Prefer reusable compiled patterns. No claim of linear whole-engine complexity. No external morphology dependency in default Core; optional Pymorphy adapter is not a validated live integration. Numeric limits, context lexicons and reading modes are partial; consult class policies before expanding them.
