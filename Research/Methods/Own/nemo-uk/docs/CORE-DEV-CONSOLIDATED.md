# M06 — Consolidated DEV comparison and ablation

Status: researcher-reported development experiments completed for five
available methods. Independent TEST and full-Core neural N1 remain open.
This report transcribes aggregate CLI results; raw local prediction and
timing artifacts were not independently retrieved or re-executed.

## Protocol

Common v0.2 calibration-only partition: 185 records, 183 uk-UA,
one en-GB, one en-US. 15 caller-lock rows excluded prospectively.
Input manifest SHA256:
f1e4e67056920ef45d0b2748681374ed782480c29ebae29fffec46fd2f8e2b07.
All methods receive the same text and format locale; no gold boundaries,
classes or caller locks. Strict sentence match against whole accepted
references. WER whitespace tokens, CER Unicode code points; select
minimum raw edit distance reference independently per metric, tie by
longer reference then lexical order. Corpus micro sums. Denominators
can differ by method. Native span metrics not available in this track.
Calibration informed development; no independent generalization claim.

B0 identity; B1 independent deterministic candidate/rule-based Core
v0.6.0, dissertation-research 5c440b896050c1d8c5ff24cdd0d162d2636644dd;
B2 deterministic routed strict WFST; B3 contextual WFST Rules with
structural protection; H1 hybrid_hard_lex, unchanged M05 runtime base
71db8d6b59449a87254167f0d2ff3abab8c99e71. N1 unavailable: neural
repository b0f289d3c71468f3a3e72b370619fdc93b790d32 contains detection
and restricted numeral experiments, not a qualified full-Core model.

## Quality

| Method | Exact | WER edits/tokens | CER edits/code points |
|---|---:|---:|---:|
| B0 | 16/185 (8.65%) | 502/1126 (44.58%) | 3250/8028 (40.48%) |
| B1 | 107/185 (57.84%) | 174/1129 (15.41%) | 888/8067 (11.01%) |
| B2 | 95/185 (51.35%) | 191/1136 (16.81%) | 731/8081 (9.05%) |
| B3 | 78/185 (42.16%) | 236/1136 (20.77%) | 1461/8081 (18.08%) |
| H1 | 180/185 (97.30%) | 7/1136 (0.62%) | 37/8081 (0.46%) |

H1 vs B1: +73/-0 paired, +39.46 percentage points. H1 vs B2:
+87/-2, +45.95 pp. H1 vs B3: +102/-0, +55.14 pp.
B1 exceeds B2 exact by 12 records (+6.49 pp), while B2 has lower
CER. B3 has fewer regressions relative to B0 (+63/-1 vs B2 +90/-11).
These are descriptive results, not significance or causal claims.

## Cumulative ablation

| Strategy | Exact count /185 | WER edits /1136 | CER edits /8081 | Adjacent improved/regressed |
|---|---:|---:|---:|---:|
| rules | 78 | 236 | 1461 | — |
| hybrid_none | 126 | 107 | 432 | 48/0 |
| hybrid_hard | 129 | 101 | 420 | 4/1 |
| hybrid_hard_evidence | 148 | 58 | 203 | 19/0 |
| hybrid_hard_agreement | 150 | 55 | 199 | 2/0 |
| hybrid_hard_temporal | 162 | 34 | 163 | 12/0 |
| hybrid_hard_composition | 162 | 34 | 163 | 0/0 |
| hybrid_hard_numeric | 169 | 22 | 84 | 7/0 |
| hybrid_hard_real | 174 | 13 | 67 | 5/0 |
| hybrid_hard_lex | 180 | 7 | 37 | 6/0 |

Largest observed incremental gains: neural selection, integer
evidence, temporal realization. Hard morphology step also changes
runtime mode. Cumulative increments depend on preceding configuration;
no isolated causal attribution. Composition equal aggregate metrics
do not establish identical outputs or redundant implementation.

## Warm performance

One fresh process per method, fixed method order, existing disk
cache, one first pass of 185 and three warm passes of 185 (555 timed
calls per method), seeded common input permutations. Sequential
service time, device synchronization for H1. All outputs byte-match
prior quality predictions according to reported benchmark.
Peak RSS = whole-process host high-water mark in bytes.

| Method | Device | Median ms | P95 ms | Mean ms | Service records/s | Peak RSS bytes |
|---|---|---:|---:|---:|---:|---:|
| B0 | CPU | 0.000125 | 0.000167 | 0.000119 | 8406800.77 | 24346624 |
| B1 | CPU | 0.794375 | 1.088334 | 0.808058 | 1237.54 | 35405824 |
| B2 | CPU | 0.980666 | 2.051542 | 1.079745 | 926.14 | 599785472 |
| B3 | CPU | 2.527792 | 23.340584 | 5.565423 | 179.68 | 713834496 |
| H1 | MPS | 3.890291 | 44.480916 | 11.822250 | 84.59 | 904151040 |

| Method | Setup including preflight s | First pass s | Warm total s |
|---|---:|---:|---:|
| B0 | 0.000001 | 0.000024040 | 0.000066018 |
| B1 | 0.228941 | 0.469078 | 0.448472 |
| B2 | 0.821339 | 2.464768 | 0.599259 |
| B3 | 0.597861 | 3.408863 | 3.088810 |
| H1 | 0.575555 | 16.235845 | 6.561349 |

B0 measures trivial identity/call overhead, not meaningful TN
throughput. H1 compared with B1: approximately 4.90x median latency,
40.87x p95 and 14.63x mean latency; higher quality and higher cost.
H1 vs B3 median ratio 1.54x. H1 uses MPS whereas other methods
use CPU; deployment configuration comparison, not controlled
same-device algorithmic speedup. Host RSS excludes explicit
accelerator allocation measurement; unified memory makes isolated
attribution difficult. First pass includes lazy initialization and
workload processing, not pure startup time. Setup includes different
preflight/import operations. No empty-cache or unseen-input claim,
no production throughput, no TTS real-time factor. Timing replicates
are repeated calls, not independent process trials.

## Remaining gates

- Preserve local numbered quality, ablation and performance reports
  with run metadata, raw predictions, hardware/environment and hashes.
  Unit-test count for the latest benchmark not separately reported.
- Close engineering comparison as descriptive DEV evidence, not M06
  independent acceptance. Do not alter methods based on these scores.
- N1 needs a qualified checkpoint and documented training exposure.
- Independent TEST requires resolving suitability, 20 pending flags,
  remaining exposure gaps and annotation/custody gates, or an explicit
  revised and limited evaluation protocol.
- If a stronger computational comparison is required, add a separate
  CPU-only track, repeated fresh-process trials, unique-surface and
  cache conditions, and accelerator memory measurement. Do not
  substitute these for independent quality evaluation.

See CORE-DEV-COMPARISON.md, CORE-DEV-ABLATION.md,
CORE-DEV-PERFORMANCE.md and CORE-TEST-COVERAGE-CLOSURE.md.
