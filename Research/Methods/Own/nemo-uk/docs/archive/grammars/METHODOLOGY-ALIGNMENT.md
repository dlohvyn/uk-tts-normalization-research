# Methodology alignment — TN Baseline v1.0

Source: user-supplied methodology snapshot dated 2026-12-12:
TN-BASELINE-v1.0.md, TN-CLASSES.md, TN-DECISION-LOG.md,
TN-GENERATOR-READING-POLICIES.md, LEXICAL-SYMBOLIC-FOUNDATIONS.md,
and the 13 class specifications. This document is an implementation
crosswalk, not a replacement for those sources or an amendment to the taxonomy.

## Scope

- Standard Core: CARDINAL, ORDINAL, DECIMAL, FRACTION, DIGIT, MONEY, MEASURE,
  DATE, TIME, DURATION, ABBREVIATION, LETTERS, SYMBOL (13).
- PLAIN/PUNCT are auxiliary labels, not additional positive TN classes.
- General Extension: TELEPHONE, ELECTRONIC, ADDRESS, IDENTIFIER.
- Domain Extensions: MATH is a candidate, not an approved Core class.
- ROMAN is notation; RANGE is structure; KEEP is a reading mode.
  VERBATIM is not a universal class in this taxonomy.
- Ukrainian verbalization is the original research scope. uk-UA is primary;
  en-GB/en-US are input-format conventions, not English engine commitments.

## Validated checkpoint

User-reported local regression artifacts for a4cdbe7, 2026-12-13:
547/547 pytest tests, 387/387 explicit normalization CSV comparisons,
58/58 candidate JSONL expected-coverage checks, 26.968 s suite duration.
Darwin arm64, Python 3.11.14, Pynini 2.1.7, NeMo 1.1.0.
These are development regressions, not independent TEST accuracy,
linguistic certification, or inference latency.

## Core implementation crosswalk

| Class | Initial implemented scenarios | Major outstanding Core scenarios / policy gaps |
|---|---|---|
| CARDINAL | Signed, grouped integer, explicit gender/case/animacy graphs | Scales, compact ranges, Roman notation by function, context selection; leading-zero quantities |
| ORDINAL | Suffixed integers 1–9999, explicit inflection | Contextual bare ordinals, Roman notation, scaled ordinals, ranges |
| DECIMAL | Comma decimals, precision retention, separator candidates | Format locales, scales/ranges, policy-filtered alternatives, contextual case |
| FRACTION | Slash and vulgar fractions | Mixed numbers, scales/ranges, contextual declension, natural alternatives and slash ambiguity |
| DIGIT | Explicit contiguous digits; automatic leading-zero heuristic | Context determines class, including single digits and grouped sequences; do not infer from zeros alone |
| MONEY | Selected major/minor currency quantities | Standalone minor units, composite amounts, fractions/mixed, scales/ranges, locale formats and currency disambiguation |
| MEASURE | Selected single-unit integer/decimal/fraction quantities | Compound units, per mille/angle, mixed and composite quantities, scale/range, contextual case |
| DATE | Numeric DMY/YMD, calendar validity | Partial/textual dates, year markers, periods including Roman centuries, short years, locale-dependent dates, contextual reading |
| TIME | Padded 24h HM/HMS | Non-padded hour, AM/PM, day periods, ranges, contextual temporal units |
| DURATION | Ordered unsigned integer hour/minute/second quantities | Decimal/fraction/mixed durations, calendar units, positional formats, ranges, TIME contrast |
| ABBREVIATION | Not implemented | ABB-01–14, source-backed lexical registry and contextual expansion |
| LETTERS | Not implemented | LET-01–18, alphabet/initialism registries and context-dependent reading |
| SYMBOL | Not implemented | SYM-01–15, symbol registry and semantic vs punctuation distinction |

Limits in the existing grammars are implementation boundaries, not
methodological limits. Coverage is scenario-level; 10/13 means initial
class implementations, not 76.9% coverage of the Core requirements.

## Cross-class and reading-policy requirements

- TAX-01/02/03/04: class by meaning/context/function, not selected reading.
  Specialized complete entities take precedence over internal components.
  E.g. 5 кг is MEASURE; кг alone may be ABBREVIATION; 100 USD is MONEY;
  USD alone is LETTERS; ₴ alone is SYMBOL. XXI століття is DATE.
- Fixed WFST classification remains the experimental baseline. Its single
  segmentation cannot resolve all context-dependent class alternatives.
  Later expose candidate class/span hypotheses before context selection.
- Preserve canonical span boundaries (e.g. only т. д. in і т. д.).
  Dual-function abbreviation dots require explicit punctuation handling.
- RP-01–06: preserve signs, significant digits, precision and fraction
  structure by default. Filter by active reading policy, not just path cost.
  Exact scale expansion only under EXPAND_VALUE; zero omission or fraction
  reduction only under permitted SIMPLIFY_VALUE. Do not infer unknown names.
- RP-04: compound separator readings for MONEY, MEASURE and DURATION
  are quarantined pending linguistic verification. Current MEASURE comma
  alternative must be treated as experimental, not accepted strict-profile gold.
- RP-06: bare долар requires uniquely identifying currency context.
  Current dollar sign → USD policy is a baseline heuristic, not a universal rule.
- FA-02 / TAX-06: unsupported/unresolved entities are not PLAIN and unchanged
  text is not automatically correct. Existing passthrough guards are a
  runtime safeguard, not a methodological classification.
- Candidate costs are heuristic. A coverage flag is not proof that all
  generated alternatives are correct or permitted under a selected policy.

## Revised roadmap

1. NEMO-05G: ABBREVIATION, LETTERS, SYMBOL, starting with source-backed
   registries; retain unambiguous specialized-entity precedence; do not
   blanket-expand all uppercase tokens or punctuation.
2. NEMO-05H: scenario coverage audit against all 13 class specifications.
   Extend missing Core grammar families using DEV only, including
   class/boundary contrasts and negative robustness fixtures.
3. NEMO-06: explicit reading-policy filtering and context-dependent
   class/span/verbalization selection; compare deterministic WFST and
   contextual hybrid configurations without redefining taxonomy.
4. NEMO-07: evaluate on common independent Core TEST, separating
   requirements and natural-text slices. Report canonical boundaries,
   classification, gold-span verbalization and end-to-end separately
   where supported; no fabricated span metrics. Preserve independent TEST
   against tuning and leakage. General/Domain Extension after Core.

No grammar/runtime changes or independent TEST modifications are made by
this alignment checkpoint. All grammar outputs remain subject to linguistic
review and applicable policy validation.

## NEMO-05G implementation checkpoint

Initial curated ABBREVIATION, LETTERS and SYMBOL grammars are implemented (see [NEMO-05G](NEMO-05G.md)). The preceding crosswalk records the pre-05G state; no scenario coverage claim is made. Local runtime validation pending. Next: NEMO-05H.


## Core-scoped digit-only identifier mapping (user decision, 2026-12-13)

A contextually recognized digit-only identifier may be operationally
classified as DIGIT in a Standard Core implementation, using
DIGIT_BY_DIGIT or an approved GROUPED_DIGITS policy. Explicit copy
protection takes precedence; ordinary quantities remain CARDINAL.
No blanket classification by digit shape. In Standard Extension,
IDENTIFIER may be the more specific class with the same reading mode.
Core and Extension class metrics must use their respective label
spaces. Complex identifier verbalization is deferred; prevent
partial normalization of their components. See PROTECTED-01A.md.
This implementation decision does not redefine the full taxonomy.
