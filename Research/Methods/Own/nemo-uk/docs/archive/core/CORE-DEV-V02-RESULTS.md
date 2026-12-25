# M05E — Frozen contextual DEV v0.2 results

Source: user-supplied Archive2412313.zip; local revision d4059a4.
Targeted regression 31/31, 0.771 s, no errors/skips.
Authorized manifest SHA256:
69b83e6c19aa8afee7d3f4aa693ac4fac639d3c80b7265466df717c2f38096f5
Both evaluation reports have matching manifest digest, frozen identity,
dataset hashes, and release_authorized=true. Annotation status:
author_authorized_AI_assisted_review; provisional source rows retained.
Runtime base 71db8d6; grammar fingerprint 70e2ba031e640e9c2afc.
400 records, 419 targets: 349 NORMALIZE, 48 KEEP, 22 DEFER.
1587 historical rows screened, zero exact conflicts, 11 shared masked
skeleton groups and shared target surfaces 23 and 73. Not independent
TEST, not independent human linguistic certification.

## Results

| Metric | CAL rules | CAL hybrid_hard_lex | VAL rules | VAL hybrid_hard_lex |
|---|---:|---:|---:|---:|
| Exact sentence | 91/200 | 194/200 | 97/200 | 177/200 |
| Correct positive span | 64/174 | 168/174 | 73/175 | 153/175 |
| Primary boundary | 171/174 | 171/174 | 170/175 | 170/175 |
| Effective boundary | 171/174 | 174/174 | 170/175 | 174/175 |
| Raw gold candidate | 149/174 | 149/174 | 156/175 | 156/175 |
| Final gold candidate | 149/174 | 174/174 | 156/175 | 165/175 |
| Selected exact positive span | 78/174 | 170/174 | 81/175 | 162/175 |
| Selective accuracy | 64/78 | 168/170 | 73/81 | 153/162 |
| KEEP | 24/24 | 24/24 | 24/24 | 24/24 |
| DEFER | 10/11 | 11/11 | 10/11 | 11/11 |
| Caller-lock violations | 0/15 | 0/15 | 0/15 | 0/15 |
| False protection | 0/174 | 0/174 | 0/175 | 0/175 |
| Extra edits | 1 | 0 | 1 | 2 |
| Unrelated edits | 0 | 0 | 0 | 0 |
| Logical MLM masked rows | 0 | 190 | 0 | 350 |
| Mixed exact sentence | 0/7 | 6/7 | 0/8 | 7/8 |

Paired sentence comparison: CAL 103 improvements, zero regressions;
VAL 80 improvements, zero regressions. VAL +40 pp exact sentence,
+45.71 pp positive span success. Hybrid CAL-to-VAL gap 8.5 pp exact
sentence. These are descriptive DEV results; family dependence and
shared constructions preclude independent-sample significance claims.

| Class | CAL rules | CAL hybrid | VAL rules | VAL hybrid |
|---|---:|---:|---:|---:|
| CARDINAL | 0/60 | 55/60 | 2/61 | 54/61 |
| ORDINAL | 4/7 | 7/7 | 4/7 | 4/7 |
| DECIMAL | 6/7 | 7/7 | 8/8 | 8/8 |
| FRACTION | 4/8 | 7/8 | 4/8 | 5/8 |
| DIGIT | 2/13 | 13/13 | 3/13 | 13/13 |
| MONEY | 6/7 | 7/7 | 5/8 | 5/8 |
| MEASURE | 7/9 | 9/9 | 8/8 | 8/8 |
| DATE | 6/11 | 11/11 | 9/10 | 9/10 |
| TIME | 5/13 | 13/13 | 5/13 | 11/13 |
| DURATION | 10/18 | 18/18 | 8/18 | 17/18 |
| ABBREVIATION | 2/7 | 7/7 | 4/7 | 5/7 |
| LETTERS | 6/7 | 7/7 | 7/7 | 7/7 |
| SYMBOL | 6/7 | 7/7 | 6/7 | 7/7 |

Unweighted mean of 13 class span rates:
CAL rules 55.4074%, hybrid 98.3974%; VAL rules 62.4432%,
hybrid 85.4735%. Balanced supplement alone (104 sentences/91
positive targets per split): CAL rules 52/91 and 66/104,
hybrid 91/91 and 104/104; VAL rules 62/91 and 75/104,
hybrid 74/91 and 87/104.

## Interpretation and error ledger

VAL 22 incorrect positive targets: ten missing final accepted
candidates and twelve available-candidate failures. One additional
sentence fails on terminal MONEY punctuation despite correct target
reading. Two boundary-mismatched edits, no unrelated edits. Examples
of remaining limitations: Roman ordinal morphology; genitive MONEY
and unsupported GBP reading; genitive/accusative fractions; grouped
cardinals; ambiguous lexical abbreviations; temporal inflection.
The source 58-му переможницю is inconsistent with the feminine
accusative reference. Flag as suspected annotation defect; keep the
frozen primary result unchanged. No post-hoc exclusions or correction.

Rules is a conservative contextual WFST rule selector, not the
deterministic routed WFST or the separate regex baseline. Its low
selection coverage matters: do not characterize this comparison as
hybrid vs all rule-based methods. Final candidate recall includes
contextually generated forms, distinct from raw WFST recall.
Logical masked rows are not elapsed latency. No claim of general
coverage or optimality. Retain immutable raw reports locally.

M05D/E complete. No further tuning using these VAL records.
