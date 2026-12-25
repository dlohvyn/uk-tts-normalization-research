# Evaluating Ukrainian normalization

[Architecture](architecture.md) · [Commands](../scripts/README.md) · [Study records](README.md)

## Regression baseline

The pre-refactoring run at `9c67635e2637d8d1401efa616520dd9f6f4b12be` passed **2,195 tests** with no failures, errors or skips. The fixtures logged 977 matching normalization outputs and 94 candidate coverage checks within that suite. One warning concerned pytest's optional node ID cache. The source tag `baseline/pre-refactor-9c67635` and report bundle were created locally. The reports are outside Git.

Use the [full suite command](../README.md#where-to-work) with a new output directory for each comparison. The runner replaces its named report files. Reduce the compiler worker count on machines with limited memory. Compare JUnit outcomes by test ID, CSV outputs by test and input, and JSONL candidate sets and costs. Compilation and setup contribute to elapsed time.

## Development experiments

| Evidence | Interpretation |
|---|---|
| [Core calibration](CORE-DEV-CONSOLIDATED.md) | Historical H1 matched 180 of 185 calibration sentences. These records informed development. |
| [Release qualification](RELEASE-v1.1.0.md) | 1,891 regression tests passed for that earlier release. Performance comparisons have specific hardware and workload conditions. |
| [Native expressions](WFST-P2-1-P2-2.md) | Compare native strict with and without expression grammars. Supplying a semantic head adds hybrid comparisons. |
| [Native identifiers](WFST-P2-3.md) | Compare expression grammars alone against expressions plus identifiers. |
| [Independent evaluation](CORE-TEST-PROTOCOL.md) | Follow the intake and exposure controls before reporting held-out results. |

The newer evaluators require an external dataset root containing `standard-core/dev.jsonl`, `standard-core/dev-synthetic.jsonl` and `standard-extension/dev.jsonl`. Keep each split separate. Use a new destination for every run.

## Why scoring policy matters

The [historical evaluator](../scripts/compare_core_dev.py) accepts any listed sentence and minimizes raw edit distance separately for words and characters. The [newer evaluator](../scripts/dev_metrics.py) constructs a reference from each span's first target for exact match, word error rate (WER) and character error rate (CER). It also records acceptance across alternate span targets.

For a synthetic example, let `1/2` have ordered targets *одна друга* and *половина*. A prediction of *половина* has zero word edits under the historical policy. The newer policy counts two word edits while still accepting the prediction. Re-score predictions under one shared protocol before comparing systems.

For each dissertation table, record source revision, method, profile, enabled passes, model revisions, dataset hashes, split, reference policy and metric denominators. Distinguish sentence-level scores grouped by class from correctness on individual spans. Use independent TEST results for generalization claims.
