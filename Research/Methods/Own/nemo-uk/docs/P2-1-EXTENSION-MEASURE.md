# Extension MEASURE (P2.1)

The opt-in `measure_realization` pass reads complete measurements after
contextual selection. It uses the existing Ukrainian MEASURE unit registry and
cardinal/ordinal graphs. It also adds binary storage units and locally
interprets dimension, ratio, tolerance, range and rate notation.

Examples include `10×20×30 см`, `−6–+2 °C`, `8±0,2 мм`, `6 л/100 км`,
`1 м 25 см` and `16 GiB`. Explicitly contextualized screen dimensions and
aspect ratios can be read without units. Unitless arithmetic and clock times
are left to the existing selector.

The flag is disabled by default and requires `hybrid_spacy_pll`. Enable
`measure_realization=True` with the P1.3 configuration. The CLI flag is
`--measure-realization`. The runtime exposes source offsets and readings in
`measure_realizations`. Caller locks and selected edits crossing a proposed
boundary prevent replacement. Unsupported forms retain the preceding selection.

The pass preserves written values and bound order. It does not convert units,
infer missing units or evaluate expressions. Unit inflection uses local
governor cues. Oblique forms are limited to the registered units with explicit
forms in the runtime.

To reproduce the paired h2e DEV comparison with local models, run

```sh
HF_HUB_OFFLINE=1 python scripts/dev_evaluation.py p21 \
  --dataset /path/to/uk-tn-spelling-dataset \
  --semantic-head .cache/semantic-head-v2.json \
  --cache-dir .cache/tn-evaluation \
  --output-dir /path/to/new-results-directory
```

The output directory must not already exist. The script writes metrics,
input hashes and changed records. Use `--limit 10` for a smoke test.
