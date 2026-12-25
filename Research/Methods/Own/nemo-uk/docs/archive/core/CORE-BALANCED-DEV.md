# M05C — Balanced contextual Standard Core DEV v0.1

Ukrainian verbalization; uk-UA primary, en-US/en-GB input format only.
All 13 classes per repository methodology crosswalk. Manual synthetic
candidate gold, not engine outputs. Full specification and linguistic
verification pending.

| Class | Example families |
|---|---|
| CARDINAL | counts, gender, oblique forms, grouping, signs, large values |
| ORDINAL | suffix, bare context, case, English suffix, Roman, large |
| DECIMAL | precision, zeros, signs, locale, grouping, genitive |
| FRACTION | proper/improper, mixed, glyph, unit, zero/equal, genitive |
| DIGIT | codes, identifiers, single digit, zeros, repetition |
| MONEY | UAH, minor, composite, currency code, decimal, genitive |
| MEASURE | integer, derived units, percentage, composite, temperature, case |
| DATE | numeric, textual, ISO, locale, leap, period, genitive |
| TIME | H24, seconds, whole hour, locative, accusative, day period |
| DURATION | units, HM/MS, composite, calendar, genitive/oblique |
| ABBREVIATION | expansion, sense, multiword, hyphen, slash |
| LETTERS | Ukrainian/English letter names, initialism, word reading |
| SYMBOL | standalone names, currency, units, typography, operators |

Each class: eight families, two records per family, four families
per partition. Six positive-only pairs, two positive/explicit-copy
pairs. 14 NORMALIZE and 2 KEEP per class. 26 guards are explicit
caller locks, not automatic detection targets. No new DEFER here;
original datasets retain ambiguity, invalid and unsupported cases.

Use balanced alone for equal class quotas, all for combined diagnostic.
Combined micro-average overweights CARDINAL. Read-as-word targets
may legitimately have equal surface and spoken output; exact output
alone cannot confirm class. Alternatives provisional, not exhaustive.
Review bare/Roman ordinals, decimal/fraction inflection, money and
measure agreement, time zero fields, abbreviation punctuation/case,
lexical modes and symbol naming. Family IDs do not guarantee
independent constructions. Masked skeleton matches and repeated
surfaces require review. External exposure ledger not supplied.
