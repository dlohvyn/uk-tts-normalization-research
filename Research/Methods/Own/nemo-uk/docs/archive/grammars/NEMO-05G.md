# NEMO-05G — Lexical and symbolic Core (initial implementation)

Source: approved 2026-12-12 methodology, LEXICAL-SYMBOLIC-FOUNDATIONS.md,
classes/ABBREVIATION.md (ABB-01–14), LETTERS.md (LET-01–18), SYMBOL.md
(SYM-01–15). Examples are provisional reading policies, not validated gold.
Resource source columns refer to methodology evidence or provisional selections;
no claim of exhaustive primary-source registry verification.

## Contracts

Four TSV registries under uk/data/lexical: abbreviation, alphabet, initialism,
symbol. Entries include reading mode, provenance and default/alternative priority
(except alphabet, indexed by script). One unique zero-cost output per accepted
surface; alternatives cost 1. Modes stored as resource metadata; the current
Candidate API exposes text and cost, not mode or provenance. No learned ranking.
Python compiles lexical mappings into WFSTs, not runtime substitutions.

- ABBREVIATION: curated dotted, dotless, hyphenated, slash and multi-component
  examples, selected initials. Explicit initial_graph spells any single Ukrainian
  uppercase initial; automatic recognition only selected Т. and Г. by policy.
  Ambiguous expansions generate alternatives. Contextual morphology is not inferred.
  The fragment т. д. is recognized without enforcing preceding і in this iteration;
  canonical recognition scope constraints remain open.
- LETTERS: automatic recognition only curated initialisms/acronyms.
  Explicit alphabet_graph(script) supports 1–32 uppercase letters of one script,
  not automatic classification. Latin names are provisional British-English
  conventions transcribed in Ukrainian. No automatic arbitrary uppercase spelling,
  standalone letters, spaced sequences, compound names or embedded letter spans.
  READ_AS_WORD may preserve spelling; this is not KEEP, though metadata is not
  yet propagated to downstream phonemization.
- SYMBOL: curated meaningful signs in complete tokens; ambiguous ¥ and ordinary
  punctuation (*, /, ., ?, —) deferred. Dollar sign alone names the sign without
  assuming currency. Symbol names are candidate readings, not universal semantics.
- Sentence-final dotted ABBREVIATION retains a punctuation dot via the existing
  suffix field; internal abbreviation dots are consumed. This heuristic does not
  resolve sentence segmentation or abbreviations immediately before closing quotes.
- Complete specialized expressions win by segmentation cost. Guards preserve
  selected unsupported scale/minor-unit/year-marker expressions and spaced
  binary math expressions; unchanged is unresolved, not proof of PLAIN.
- Shared registry filename numeric_grammars.py retained for compatibility;
  it now holds all 13 Standard Core classes. No General/Domain Extension classes.

## Verification

python scripts/run_tests.py

python scripts/sentence_candidates.py 'Київська обл.' --show-tags
python scripts/sentence_candidates.py 'ЗСУ та 100 USD' --show-tags

Regression tests cover explicit lexicons, sentence tags, competing classes,
punctuation, candidate sets, and unresolved passthrough. Test-only tag checks
are not canonical character-offset detection metrics. No independent TEST edits.
Next: scenario-level audit against all 13 class matrices and reading-policy
constraints before claiming Core coverage.

## Regression correction (13a71e6)

Local report: 628/631 tests passed, 455/455 recorded normalization comparisons,
63/63 recorded candidate coverage checks. Two failing sentence assertions
expected one tag for two independent lexical entities (initials Т. and Г.;
initialisms USB and НАТО). Corrected the expected tag multiplicity; no
classification or spoken-output change for these sentences.

A genuine initial-domain defect came from closure(..., 0, max_letters - 1)
with max_letters=1: upper=0 means unbounded repetition in Pynini. Return
one atom directly for length one in alphabet_graph and digit_graph, which
had the same latent defect. Tests cover lengths 1, 2, 32 in both alphabets
and digits, and positive/negative initial boundaries. Original rejection
of ТГ. remains tested. No taxonomy, reading policy or TEST corpus changes.
Local runtime verification pending.
