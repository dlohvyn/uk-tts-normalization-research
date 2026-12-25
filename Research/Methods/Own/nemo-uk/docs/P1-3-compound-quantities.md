# P1.3 — compound amounts and durations

The experimental `compound_quantities` runtime option composes complete MONEY
and DURATION expressions after contextual selection. It is off by default and
requires `hybrid_spacy_pll`. It uses the existing Ukrainian cardinal and ordinal
graphs and the duration and scale registries. Original source intervals and
caller locks are preserved. The result includes
`compound_quantity_realizations` diagnostics.

Supported examples include `−255.60 GBP`, `20 грн 50 коп.`, `протягом 2 год.`,
`від 1 до 2 год`, and `1 год 15 хв–2 год 30 хв`. Decimal precision, signs, and
bound order are retained. Currency minor units use the currency's declared
precision. Positional durations require explicit P1.2 duration evidence.
Ambiguous or unsupported expressions fall back to the earlier selection.
Decimals use minor units only when their written precision matches the
currency's precision.

For a P1.2 comparison, enable the same P1.2 options and add
`compound_quantities=True` to `RuntimeConfig`. The CLI flag is
`--compound-quantities`. For example, with a local compatible semantic head:

```python
from uk_tn_runtime import HybridRuntime, RuntimeConfig

model = HybridRuntime(RuntimeConfig(
    mode="hybrid_spacy_pll",
    semantic_head_path="/path/to/semantic-head-v2.json",
    optimization_profile="h2e",
    morphology_strategy="agreement",
    structural_protection=True,
    integer_evidence=True,
    temporal_realization=True,
    compound_composition=True,
    numeric_context=True,
    quantity_realization=True,
    lexical_context=True,
    temporal_digit_context=True,
    compound_quantities=True,
))
print(model.normalize("Протягом 2 год.").text)
```

This pass uses explicit currency/unit aliases and local governor cues. It does
not convert currencies or units, repair invalid values, infer missing currencies,
or provide a general Ukrainian syntactic parser. Text with an explicit literal
copy instruction is left to the existing selection. The grammar is deliberately
bounded to supported numeric precision and the registered units.
Integer amounts support up to 15 digits and decimal fractions up to six.
English duration unit aliases are also supported.

To reproduce the paired DEV comparison with local model files, run

```sh
HF_HUB_OFFLINE=1 python scripts/dev_evaluation.py p13 \
  --dataset /path/to/uk-tn-spelling-dataset \
  --semantic-head .cache/semantic-head-v2.json \
  --cache-dir .cache/tn-evaluation \
  --output-dir /path/to/new-results-directory
```

The script writes summary metrics, input hashes and changed records. The
output directory must not already exist. Use `--limit 10` for a smoke test.
