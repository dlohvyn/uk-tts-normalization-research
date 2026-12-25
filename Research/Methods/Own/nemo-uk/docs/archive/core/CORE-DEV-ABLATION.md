# M06C-01 — Cumulative calibration ablation

M06B internal + B1 comparison completed on 185 no-lock CAL rows.
N1 unavailable as a full Core sentence-normalization checkpoint.
B02 detector/classifier cannot evaluate verbalization; numeral joint
uses regex boundaries and one unsigned integer 1–99 with restricted
nouns/plans. No checkpoint tracked; TN-OWN-15 is a training plan,
not an approved full-Core trained release. Do not use identity,
fixture replay, untrained heads or a partial detector as N1.
Neural branch inspected at b0f289d3c71468f3a3e72b370619fdc93b790d32.
A future scoped numeral experiment needs separate scope and label.

Proceed with predeclared M06C cumulative ladder (CORE-INDEPENDENT-
EVALUATION.md), DEV calibration only. Existing B3 and H1 endpoints
reused, validate hashes, configs, identity, input order. Run eight
intermediate presets, in order. Each run gets a fresh runtime; no
training or parameter search. Existing immutable outputs preserved;
resume completed stages on rerun if metadata matches.

    python tests/test_core_dev_ablation.py
    python scripts/compare_core_dev_ablation.py predict --cache-dir .cache/strict
    python scripts/compare_core_dev_ablation.py score

Use same device/head/cache argument as B3/H1. Option --strategy
may be repeated for smaller batches; all eight default. Four
synthetic tests added, local execution pending. Score strict
sentence, WER/CER, paired adjacent differences. No runtime
benchmark or native spans here; cumulative effects depend on order.
No TEST/VAL access or method changes.

## M06C-01 reported results

Input manifest SHA256 f1e4e67056920ef45d0b2748681374ed782480c29ebae29fffec46fd2f8e2b07.
185 records per preset, all ten present. Exact counts in ladder order:
78, 126, 129, 148, 150, 162, 162, 169, 174, 180.
WER edit counts (denominator 1136): 236, 107, 101, 58, 55, 34, 34, 22, 13, 7.
CER edit counts (denominator 8081): 1461, 432, 420, 203, 199, 163, 163, 84, 67, 37.
Adjacent improvements/regressions: +48/-0, +4/-1, +19/-0,
+2/-0, +12/-0, +0/-0, +7/-0, +5/-0, +6/-0.
No isolated causal claims; composition equal aggregate correctness
and edits does not prove identical strings or redundancy. Unit-test
count not separately reported. CAL-only descriptive result.
