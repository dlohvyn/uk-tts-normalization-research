# Extension MATH (P2.2)

The optional `math_realization` pass reads complete mathematical expressions
after contextual selection. Enable it with the P2.1 configuration and
`math_realization=True`, or use the CLI flag `--math-realization` with
`hybrid_spacy_pll`. It is disabled by default. The runtime exposes source
offsets and readings in `math_realizations`.

Supported forms include arithmetic, comparisons, parentheses, Greek and Latin
single-letter variables, square roots, and superscript or caret powers.
Examples include `(4+5)×2`, `x≤3/5`, `√25` and `x²`. Decimal and numeral
forms use the existing Ukrainian morphology graphs. Comparisons inflect the
right operand and square roots use the genitive. Expressions are read in
written order and are never evaluated.

ASCII minus, slash and multiplication require local mathematical evidence or
a standalone expression. The pass avoids URLs, email addresses, inline code,
common date shapes, scientific notation and locally identified tolerances.
Bare numeric slashes retain the existing fraction interpretation unless division is explicit.
Fraction notation and measurement dimensions can be ambiguous. Unsupported
forms, caller locks and edits crossing the proposed boundary retain the
preceding selection. The implementation uses one canonical reading per
expression, so equivalent reference phrasings may still differ.

To reproduce the paired h2e DEV comparison with local models, run

```sh
HF_HUB_OFFLINE=1 python scripts/dev_evaluation.py p22 \
  --dataset /path/to/uk-tn-spelling-dataset \
  --semantic-head .cache/semantic-head-v2.json \
  --cache-dir .cache/tn-evaluation \
  --output-dir /path/to/new-results-directory
```

The output directory must not exist. The script writes input hashes, metrics
and changed outputs. Use `--limit 10` for a smoke test.
