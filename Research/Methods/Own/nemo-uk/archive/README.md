# Archived experiments

These experiments preserve earlier baselines for the Ukrainian normalization study. Run commands from the repository root after [setup](../docs/setup.md).

| Study | Entry point | Notes |
|---|---|---|
| ARCH-01 | [run_arch_benchmarks.py](scripts/run_arch_benchmarks.py) | [Monolithic and routed inference](../docs/archive/architecture/ARCH-01.md) |
| LM-01 | [english_lm_smoke.py](scripts/english_lm_smoke.py) | [Upstream English smoke test](../docs/archive/language-models/LM-01.md) |
| OPT-03A through OPT-05A | [Comparison scripts and experimental implementations](scripts/) | [Optimization studies](../docs/archive/README.md) |
| OPT-10 | [compare_opt10.py](scripts/compare_opt10.py) | [Cumulative benchmark](../docs/archive/optimization/OPT-10.md) |

## Verification

The default pytest configuration collects [active tests](../tests/). Run the archived suite explicitly and write its report separately.

```sh
python -m pytest -q archive/tests --junitxml=outputs/archive-tests.xml
python -m pytest -q tests/test_opt11.py --junitxml=outputs/native-validation.xml
```

The second command includes the comparison checks shared with the active validators. Model benchmarks require the original inputs, local models and caches described in the study notes.

## Dependencies

Archived commands use the active [script utilities](../scripts/README.md) and [comparison metrics](../scripts/comparison_metrics.py). Keep the two directories under this repository root. Active validation works independently of the archive.

For exact historical hashes and timing comparisons, use the revision cited in each study. Before relocation, these files lived under `scripts/` and `tests/` at revision `c21f80d`.
