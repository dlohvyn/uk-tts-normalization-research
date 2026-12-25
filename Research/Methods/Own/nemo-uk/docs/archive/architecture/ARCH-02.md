# ARCH-02 — Bounded automatic hypotheses and exact reconstruction

Parent ce01bfe, Archive-13-15.zip: 1384/1384 regression tests,
967/967 comparisons, 94/94 candidate coverage. STRICT, K=128,
18 fixed development inputs: exact text/weight equality 18/18 cold
and 18/18 cached. Separate fresh processes.

| Metric | Monolithic | Routed |
|---|---:|---:|
| Cold first pass (s) | 107.760564 | 82.701275 |
| Cold peak process RSS (bytes) | 3573612544 | 2613100544 |
| Cached first pass (s) | 0.899028 | 0.933162 |
| Cached peak process RSS (bytes) | 794509312 | 637616128 |
| FAR total (bytes) | 165203748 | 163376310 |
| Cached median of per-sample medians (s) | 0.0004042915 | 0.0004236978 |

Cold first pass -23.3%; cold RSS -26.9%; cached RSS -19.7%;
cached warm latency +4.8%. No corpus-level accuracy or general
speedup claim. Full regression 148.412 s includes first lazy
class/locale/DATE compilation. Keep both baseline backends unchanged.

## Implementation

- hypothesis_analysis.py: bounded N-best raw classifier paths with
  separate classification costs. Retain actual baseline primary path.
  Default max_paths=8 (hard 32), delta=2.0, max_probes=32 (hard 64),
  per-hypothesis candidates=8 (hard 128), input 4096 code points.
  Search on the existing WFST, not a complete segmentation enumeration.
  No guarantee of exhaustive hypothesis coverage. Limit flags are
  conservative indicators; they do not prove actual omitted results.
- For each accepted path, route existing prepared fields, compose
  selected class graphs, extract local weighted candidates, keep
  offsets and path provenance. Discard alternate paths with typed
  subspans intersecting a larger unclassified primary span, rather
  than partially normalizing a protected compound. Reject invalid
  alternate serializations and report count; primary failure raises.
  Path provenance is diagnostic, not independent class probabilities.
  Candidate costs are conditional on interpretation. Local Top-K
  is for selection, not a replacement for global exact ARCH-01 Top-K.
- Shape shortlist on complete primary spans calls existing explicit
  probes: integer CARDINAL/DIGIT, colon TIME/HM/HMS/MS, slash
  FRACTION/DATE only when format locale permits. No new linguistic
  relations, guessed context, automatic ordinal inference, arbitrary
  uppercase detection or implicit locale assignment. Leading zeros
  remain unresolved as CARDINAL if the grammar rejects them.
- reconstruction.py: explicit alternative/candidate choices, verify
  code-point offsets and original surface, reject overlaps/duplicates,
  preserve original punctuation and whitespace outside chosen spans.
  Restore dual-use sentence-final abbreviation dot by default.
  This API is separate from baseline-compatible whitespace handling.
  Cross-path combinations are allowed if nonoverlapping; linguistic
  compatibility is not inferred. No automatic selection or fallback.
- Existing serialization limitations, unclassified vs PLAIN distinction,
  and shared monolithic classifier remain. A high-cost alternate path
  is not necessarily valid semantically. No independent TEST edits.

## Validate

    python scripts/run_tests.py --target tests/test_hypothesis_analysis.py --output-dir outputs/arch02 --cache-dir .cache/regression
    python scripts/analyze_sentence.py 'Час 2:30. Код 25.' --cache-dir .cache/regression
    python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression

Targeted tests exercise limits, alignment, valid/invalid alternatives,
explicit selection and original-context reconstruction. Full suite
remains necessary before changing public API defaults. Source fingerprint
changes; first run regenerates artifacts. No new dependencies.
Runtime validation pending. Next: automatic contextual selection using
structured evidence, hypothesis-recall evaluation, class/span conflict
resolution and KEEP/fallback policy. Compare with fixed-classification
baseline on separate data; do not tune independent TEST.
