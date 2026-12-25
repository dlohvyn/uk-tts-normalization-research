# NEMO-04A — Weighted cardinal candidates

## Contract

`uk.candidates.generate_cardinal_candidates(raw, max_candidates=32)`
returns a list of unique `Candidate(text, cost)` values for one complete
CARDINAL expression. Unsupported expressions return an empty list.
The original deterministic sentence normalizer is unchanged.

The relation is a weighted union of the existing 21 feature-conditioned
graphs (six cases × three genders, plus three animate accusative variants).
The original default branch has cost 0; all other branches cost 1.
Duplicate strings retain the minimum tropical path cost.
The full bounded candidate set is extracted with unique shortest paths
before deterministic sorting by cost and text, then truncated.
These costs are heuristic priors, not probabilities or contextual scores.

One preferred form per feature bundle is generated; alternative lexical
inflections and collective numerals are not exhaustively modeled.

## Usage

```sh
python scripts/cardinal_candidates.py '2'
python scripts/cardinal_candidates.py -- '-25'
python scripts/run_tests.py
```

The report `outputs/candidate-results.jsonl` contains actual candidate strings,
costs, expected subsets and coverage for explicit test cases.
Coverage of a development test is not independent oracle accuracy.

No neural dependencies or upstream API changes in phase A.


## Phase B — Sentence candidates

```sh
python scripts/sentence_candidates.py 'Я маю 2 книжки.' --show-tags
python scripts/sentence_candidates.py 'Маю 2 книжки і 5 олівців.' --max-candidates 16
```

A shared sentence classifier first selects one minimum-cost segmentation,
with raw CARDINAL values retained in tags. The shared sentence verbalizer
then expands cardinal tags using the weighted morphological relation.
Plain and protected tokens retain their existing behavior. Candidate costs
are the sum of verbalization costs, excluding fixed segmentation cost.
No identity or alternate segmentation paths are introduced by expansion.

The public API `generate_sentence_candidates(raw, max_candidates=32)` returns
up to 128 distinct complete strings (configured K in [1,128]). Extraction
uses unique shortest paths, not an explicitly enumerated Cartesian product.
Equal-cost candidates at the K cutoff may vary; returned candidates are sorted
by cost and text. Whitespace follows the existing grammar's policy; full
upstream preprocessing and protected markup are not added in this step.
Unsupported compound entities retain the baseline limitations. The baseline
Normalizer and its deterministic API are unchanged. Sentence candidates are
available via a separate experimental API; there is no context ranker yet.
The JSONL test report distinguishes cardinal and sentence cases via `kind`.
