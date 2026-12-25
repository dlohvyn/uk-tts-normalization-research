# Script guide

Run commands from the repository root after [setup](../docs/setup.md). Use [the packaged CLI](../runtime/src/uk_tn_runtime/cli.py) for routine inference. Earlier experimental runtimes remain here for reproduction.

| Task | Starting point |
|---|---|
| Inspect sentence tags and weighted readings | [sentence_candidates.py](sentence_candidates.py) |
| Inspect aligned hypotheses | [analyze_sentence.py](analyze_sentence.py) |
| Compile profiles and run regression tests | [run_tests.py](run_tests.py) |
| Compare native expressions and optional hybrid configurations | `python scripts/dev_evaluation.py expressions` |
| Compare native identifier behavior | `python scripts/dev_evaluation.py identifiers` |
| Reproduce compound quantity, measurement and math experiments | `python scripts/dev_evaluation.py p13`, `p21` or `p22` |
| Reproduce earlier calibration | [compare_core_dev.py](compare_core_dev.py) |
| Audit potential TEST overlap | [Protocol](../docs/CORE-TEST-PROTOCOL.md) and [exposure screening](../docs/CORE-TEST-EXPOSURE.md) |

Append `--help` to see the options for each experiment. The five DEV commands use [one runner](dev_evaluation.py) for split loading, input hashes, model configuration and report writing. [Shared scoring](dev_metrics.py) counts edits against the first target and tracks alternate readings separately. The earlier Core evaluator shares the distance calculation but retains its own reference selection policy.

## Validation and archived experiments

[OPT-11](validate_opt11.py) and [OPT-12](validate_opt12_stress.py) use [shared comparison metrics](comparison_metrics.py) to check output, decision rank and score equivalence. Run `python -m pytest tests/test_opt11.py` to check these contracts without model downloads.

The [experiment archive](../archive/README.md) contains the earlier optimization implementations, architecture benchmarks and English smoke test. The active benchmarks and tests still use `hybrid_runtime.py`. Keep the data audit scripts together because several load their dependencies by filename.
