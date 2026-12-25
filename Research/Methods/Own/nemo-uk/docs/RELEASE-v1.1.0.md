# NeMo-UK v1.1.0 — Optimized Standard Core

Research release qualified 2026-12-13 (local Darwin arm64 environment).
Exact regression-tested source: 534dafa8dbb2999363c7550bec2a73652a5b616d
Native runtime implementation: 2fca1da3ae61bb5769286df67509bd3333acca48
Historical integration gate: 7ae44f699fbc80d1c3dcec1b4a494f878b0d92dc
Release branch: release/v1.1.0 (documentation-only child of tested source).
Repository version tag v1.1.0 is distinct from distribution version
uk-tn-runtime 0.1.0, preserved for environment reproducibility.
Do not advance release branch or retarget tag.
Prior v1.0.0: b52deed03c1212c6618ceddf617e1df1f62b2f49.

## Runtime profiles

h1: compatibility default; original inference path.
h2d: masked-position vocabulary projection, bounded 128-entry probe
cache per runtime, single classifier lattice, sentence-only pooling.
h2e: h2d + equal-length cross-candidate PLL batching, preferred
explicit optimized profile. No automatic linguistic flag changes.
No grammar coverage or routing policy changes.
Use the same hybrid strategy settings as H1 (see CORE-DEV-CONSOLIDATED).
API RuntimeConfig(optimization_profile="h2e", ...); CLI
--optimization-profile h2e. Sequential runtime, not thread safe.

## Qualification evidence

OPT-10: nine fresh processes, 6660 timed requests, three rotated
blocks, 185 CAL records. All six gates passed. H2e vs H1 median
paired mean latency reduction 36.16% warm, 15.19% initially empty
surface cache. Service throughput 135.60 vs 86.57 records/s.
Median host RSS +5.29%, no total memory saving claim.
OPT-11: native h1/h2d/h2e all matched respective experimental
references exactly (including PLL scores on 20 score pairs each).
OPT-12: 22 hand-authored stress cases, two passes per profile,
132 successful executions, 9/9 invalid inputs rejected, all
analysis/semantic/decision/output fingerprints matched.
No PLL invocation in stress cases (nested score_checks.passed=false
means no comparisons; main gate passed). No independent TEST.
Full pytest: 1891 passed, 0 failures/errors/skips, 44.650 s;
977 normalization CSV assertions and 94 candidate coverage
assertions passed. Editor inspected uploaded archive and cross-checked
JUnit counts, worker/reference SHA hashes, native/stress source
identities and exact stress validation fingerprints. Did not rerun
model inference or pytest. Test count is not corpus accuracy.

## Artifact integrity

Researcher archive 412414124.zip:
87a31e64516a88449e98cfe085d7c9877baebe241e0d8bd5e065de0c84127853
Local paths relative to archive:
- m06b-dev-calibration-v1/manifest.json: f1e4e67056920ef45d0b2748681374ed782480c29ebae29fffec46fd2f8e2b07
- m06b-dev-calibration-v1/opt10-01.json: 68abfc60e9c753915c0f88b485722981118defaa643b089ef7281067b53b14b6
- m06b-dev-calibration-v1/opt11-01.json: 2a462b60e5274291ce3a09fe9969db170de125f15ddd3a77cb67f03d136896ed
- m06b-dev-calibration-v1/opt12-stress-01.json: c7d783f9a81c8f3a0bbbb4133669adcd87fd00851c63f9cc5b96ba1da7118431
- opt12-regression-v1/test-report.xml: 322a3006fafec5b37c2c3c005fc9032e25333036a34c66901253c49aa7debd48
- opt12-regression-v1/test-report.md: 2296161cd16f2745d89cc796a12cfc9bf02850b6f4fbe39db8c84141314fee5e
- opt12-regression-v1/normalization-results.csv: a0dc09b6c02ae43adb025d940123c4c3219891e63bfaded2ad9423694d329706
- opt12-regression-v1/candidate-results.jsonl: 167fedbca59223788ad8a894b5fde8930f731e0546da5acd617626bf6b2fc954

Runtime tree SHA256 51dbac2692c8019220f35991a648e4c16dae91a440d2ed6c1a4d32d58d4d7192
Overlay tree SHA256 d63922abdd8688e77c67d6e2bc09bef1156e57d71bf146cb865e6a18d7bcae9c
Grammar fingerprint 70e2ba031e640e9c2afc
Semantic head SHA256 f7ad66c74258882768d6cef99176d380dbc515c623c0c973c3067add6b90dd2c
Semantic training SHA256 7da8c27dd72a117fb116c33f3dcdcaeb8091b0f8f15909934c5ee8dbb541a4b9
Model ukr-models/xlm-roberta-base-uk @ e68ebff4c43f1a9db1027f728508a984b34dd224.
Python 3.11.14, Darwin arm64; pynini 2.1.7, NeMo 1.1.0,
numpy 2.4.6, torch 2.15.0, transformers 4.57.6, sentencepiece 0.2.3,
protobuf 7.37.0, spacy 3.8.21, uk-core-news-sm 3.8.0.
Archive retained locally, not committed (contains DEV data and
predictions). Preserve actual model/head/FARs and environment
separately. Git source ref does not freeze local artifacts.

## Scope and follow-up

Engineering research qualification only. No production SLA,
generalization, independent TEST, GPU peak-memory or exhaustive
format coverage claims. N1 separate neural method remains pending.
OPT-02 policy changes, quantization/distillation deferred.
No TEST or source data committed in this freeze. Standard Extension
development should branch from this release; preserve Core regression.
