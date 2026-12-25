# ARCH-05B.1 / B.2 — Reusable feature graphs and persisted semantic head

Parent 5b13e0b: unused XLM-RoBERTa pooler disabled (local
verification pending). ARCH-05A parity already passed before fix.
No grammar, selection policy or independent TEST changes.

## B.1

FeatureGraphs lazily retains exactly 21 deterministic CARDINAL
feature relations per provider. Existing surface LRU remains bounded.
Evicting a surface no longer recompiles the feature relations.
Use existing rewrite operations and retain all syncretic feature
bundles. Keep graphs in memory for provider lifetime; no new FAR
format or fingerprint change. Graph state count is not a RAM measure.
Tradeoff: increased resident memory; measure RSS separately later.
Parity check compares original bulk audit to 8 distinct values,
then repeats after eviction, plus a cache hit. Separate graph
compile/rewrite time, surface timing and states. No latency claim
until local run.

## B.2

Explicit export of the existing v0.2 TRAIN-only logistic head.
JSON versioned numeric scaler mean/scale and classifier coefficients/
intercept/classes, pinned XLM-RoBERTa revision, dimension 768,
original marked-span sentence mean feature contract, training hash,
library versions and checksum. Atomic write. No pickle or executable
deserialization. Checksum detects corruption, not authenticity.
Artifact path supplied explicitly; only use trusted local artifacts.
Validate dimensions, finite values, positive scales, class inventory,
model identity and feature contract. No automatic retraining on
artifact load failure. Legacy no-path training retained for existing
experiments. Runtime artifact mode does not call training generator
or sklearn fit; still loads encoder and computes embeddings.
Numeric replay matches sklearn float32 scaler rounding and stable
multinomial log-softmax. Export checks all 210 DEV embeddings
against the original head (including reload), not quality evaluation.
Training hash records provenance; does not authenticate gold or
independent exposure. Encoder/MLM still separate model instances.

## Run

    python scripts/run_tests.py --target tests/test_arch05b.py --target tests/test_hybrid_runtime.py --target tests/test_context_encoder.py --output-dir outputs/arch05b --cache-dir .cache/regression
    python scripts/verify_feature_graphs.py
    python scripts/export_semantic_head.py
    python scripts/verify_hybrid_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --output outputs/runtime-parity-arch05b.json

Expected 26 targeted tests (11 + 7 + 8). Artifact default:
.cache/semantic-head-v2.json. Keep original LM-16 report as reference.
Reports: outputs/feature-graph-reuse.json,
outputs/semantic-head-export.json, outputs/runtime-parity-arch05b.json.
Local runtime verification pending. No new dependencies or downloads
with existing model cache.

    python scripts/normalize_hybrid.py --mode hybrid_spacy_pll --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json "Працюємо з 4 командами."

Next B.3: shared encoder/MLM weights with representation and score
parity gate, B.4 standalone package ownership. Do not change
semantic/morphology policy during consolidation.


## B.1 validation and B.2 precision correction

Archive(20261213-165900).zip at ed1753a: 23/24 tests passed;
test_json_head_parity failed, maximum absolute log-score delta
6.57774358e-06. Artifact export report absent. Graph reuse passed
17/17 comparisons, 21 graphs, 74055 states, 336 rewrites, 0 failures.
First compilation 1.173 s; subsequent unseen values 1.14–9.56 ms
in first pass. Cache hit 0.0066 ms. Not a full normalization latency
or memory benchmark.

Schema v2 stores classifier coefficient/intercept dtypes and casts
scaler parameters to input dtype before arithmetic, matching current
sklearn scaler behavior. Use stable log-softmax, bounded score
tolerance (atol 2e-5, rtol 2e-6), and exact argmax parity. Two new
tests cover float32 roundtrip and near-tie decision regression.
Regenerate artifact; v1 artifacts rejected rather than silently
assuming dtype. Final output and decision parity gate unchanged.
Original LM-16 report recovered from Archive111.zip (d20f3e0);
place at outputs/hybrid-performance.json or use --reference.
Do not regenerate reference at the new revision just to pass parity.
Local verification pending.
