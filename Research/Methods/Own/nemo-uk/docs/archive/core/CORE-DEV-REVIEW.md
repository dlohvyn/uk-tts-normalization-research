# M01 review ledger — grouped decisions before annotation freeze

All 192 records remain provisional. Source review identified the following
policy/linguistic questions. Do not approve the corpus by running the engine.
Calibration diagnostic may be run now; validation locked by default until
reviewed. Do not tune on validation. Historical gold stays immutable.

| ID | Scope | Proposed resolution | Status |
|---|---|---|---|
| R01 | 72 CARDINAL morphology | Retain grammatical case of numeral; gender only when meaningful, animacy only for accusative. Review valid oblique variants (especially endings 5–9, compound tens); accepted list not exhaustive yet. | Review |
| R02 | 24 CARDINAL/DIGIT contrasts | Core DIGIT for context-supported codes incl. leading zeros; quantity CARDINAL; underdetermined context DEFER. Preserve order; do not interpret leading zeros as quantity. | Core mapping approved; individual readings provisional |
| R03 | Temporal ambiguity | Explicit HM/MS convention required for conservative profile. Context-only travel/audio clues may be pragmatically sufficient for a different policy, not automatically erroneous. | Review |
| R04 | TIME/DATE inflection | Review grammatical case in running text, e.g. oblique time after о/об, dates after відбудеться, zero-minute reading. Do not adopt nominative merely because WFST supplies it. | Review |
| R05 | 12 compound DURATION | Complete span includes number and unit, including oblique unit surface. Interpret positional HM/MS separately from written unit amounts. | Review |
| R06 | Protection 48 + mixed controls | Explicit source locks immutable. Opaque complex extension spans structurally protected under Core; numeric-only copy requested in context not automatic detector scope. | Architecture approved; contextual copy recognition pending |
| R07 | Invalid and unsupported | Invalid complete values KEEP, valid unsupported DEFER; no automatic repair. Review MONEY terminal dual-use dot and full boundary. | Review |
| R08 | Multiple spans | Preserve separators and unaffected text; annotate all intended edits and independently review extra lexical targets. | Review |
| R09 | Exposure | Exact canonical text check against tracked/generated prior fixtures; report external corpus screening unavailable until ledger supplied. Family IDs not proof of independent linguistic constructions. | Pending |
| R10 | Release | Freeze reviewed annotations, source hashes, decision ledger; only then run validation. Independent TEST separate. | Pending |

## Focus review examples

- ctx-core-v01-cal-040 / val-043 / val-047: animate accusative compounds.
  Review accepted numeral alternatives jointly with the unchanged noun.
- ctx-core-v01-val-057..060: instrumental variant inventory.
- ctx-core-v01-cal-103 / val-115: scheduled time after о/об.
  Consider whether full hour/minute reading needs a different convention.
- ctx-core-v01-cal-104 / val-116: whole hours, zero-minute policy.
- ctx-core-v01-cal-105..108 / val-117..120: DEFER vs pragmatic interpretation.
- ctx-core-v01-cal-121..126 / val-127..132: full compound duration boundary.
- prot-v01-cal-numeric_record_key-guard and val-numeric_inventory_key-guard:
  explicit textual copy requests (not caller locks); keep distinction.
- prot-v01-val-invalid_minor_currency-guard/control: terminal abbreviation dot.
- All accepted variants are candidate gold, not exhaustive until review.

Record review decisions by group and exception rather than requiring
192 individual messages. No source annotations changed in this batch.
