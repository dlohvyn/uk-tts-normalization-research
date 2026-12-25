# P2.1–P2.2 in the Ukrainian WFST pipeline

The opt-in expression grammars run in the existing Ukrainian classifier and
verbalizer. The classifier emits `math`, `measureexpr`, case-specific
measurement tokens, and contextual dimension and ratio tokens. The verbalizer
expands them with the same compiled relations. No Python text replacement,
arithmetic evaluation, language model, or hybrid selection pass is involved.

The default path remains unchanged. Use the existing sentence API to enable
the extension.

```python
from nemo_text_processing.text_normalization.uk.sentence_candidates import normalize_sentence

normalize_sentence("Обчисліть вираз 7+2.", profile="strict", wfst_extensions=True)
normalize_sentence("Довжина до 2,5 м.", profile="strict", wfst_extensions=True)
```

The underlying NeMo components also accept `wfst_extensions=True` on both
`ClassifyFst` and `VerbalizeFinalFst`. Enable it on both components. The
upstream `Normalizer` constructor does not expose this option. Its components
can be set after construction.

```python
from nemo_text_processing.text_normalization.normalize import Normalizer
from nemo_text_processing.text_normalization.uk.taggers.tokenize_and_classify import ClassifyFst
from nemo_text_processing.text_normalization.uk.verbalizers.verbalize_final import VerbalizeFinalFst

cache = "/path/to/uk-far-cache"
normalizer = Normalizer(input_case="cased", lang="uk", cache_dir=cache)
normalizer.tagger = ClassifyFst(cache_dir=cache, wfst_extensions=True)
normalizer.verbalizer = VerbalizeFinalFst(cache_dir=cache, wfst_extensions=True)
normalizer.normalize("Обчисліть вираз 7+2.")
```

The direct component constructors use the existing legacy profile. Use the
sentence API above for the strict profile, date routing and candidate APIs.

## Rules

- `uk/taggers/expression_numbers.py` shares case-conditioned integer,
  decimal and bounded proper-fraction relations with the expression grammars.
- `uk/taggers/measure_expression.py` covers units, signed ranges, compatible
  mixed-unit ranges, dimensions, tolerances, rates, selected mixed units and
  scaled quantities. Unit forms live in
  `uk/data/numbers/measure_expression_forms.tsv`.
- `uk/taggers/math.py` covers written-order arithmetic, comparisons, one level
  of parentheses, square roots, powers and single-letter Latin and Greek
  variables. It does not calculate values.
- `uk/wfst_extensions.py` adds weighted token alternatives and bounded
  finite-state context cues. Ambiguous slash, multiplication and ratio
  expressions need a local cue. Bare numeric division needs a division or
  operation cue. Date, code, phone and scientific notation shapes are
  protected from math classification. Explicit copy requests, opaque labels and
  model identifiers such as `LM 7 A` retain the original sentence classifier.
  The original token path remains available. Explicit English locales retain
  the existing locale-aware path for comma-bearing numbers.
- `uk/taggers/tokenize_and_classify.py` and
  `uk/verbalizers/verbalize_final.py` connect these relations to the
  sentence graphs. Extension FARs have separate cache keys.

Coverage is finite. The grammar uses one canonical reading per form and
cannot reproduce every accepted paraphrase. Context cues are heuristic and
can be ambiguous. Unsupported syntax falls back to the existing classifier.
For production, evaluate on held-out data before enabling the option.

## Validation

Run from the repository root with the extension installed into the NeMo
checkout as described in the README. Use a new output directory.

```sh
python -m pytest -q tests/test_wfst_expressions.py
HF_HUB_OFFLINE=1 python scripts/dev_evaluation.py expressions \
  --dataset /path/to/uk-tn-spelling-dataset \
  --cache-dir .cache/tn-wfst-expressions \
  --output-dir /path/to/new-results-directory
```

The evaluator compares strict native WFSTs with and without the extension on
all three DEV splits. The `--profile` option selects `strict` (default),
`legacy`, `simplify` or `expand`. It writes input hashes, corpus and sentence-class
metrics, all predictions and changed records. Use `--limit 10` for a smoke
test. Supply `--semantic-head /path/to/semantic-head-v2.json` to also
re-run the P2.1 and P2.2 h2e hybrid baselines using their local models. The
hybrid requires the strict profile and the existing runtime dependencies and model files.

The first graph compilation can take several minutes and substantial memory.
Cached FARs are content-addressed and specific to the installed versions.
DEV was used to design these rules. Independent TEST evaluation is still
needed.
