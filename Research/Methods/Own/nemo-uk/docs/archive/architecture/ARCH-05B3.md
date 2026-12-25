# ARCH-05B.3 — Shared XLM-RoBERTa backbone

## Verified parent

Archive1234.zip, revision 115d60a: 26/26 tests in 1.391 s.
Feature relation 17/17 (ed1753a); 21 graphs, 74055 states.
Runtime parity 208/208 outputs, 156/156 contextual decision
signatures against original LM-16 d20f3e0. Training digest
7da8c27dd72a117fb116c33f3dcdcaeb8091b0f8f15909934c5ee8dbb541a4b9
matches reference. Artifact v2, float32 coefficients/intercept;
210/210 argmax matches, max absolute log-score delta 9.536743e-7.
Seven provenance misses, 22 hits, zero failures; 1.1886 s total
versus 8.825 s before graph reuse (separate reports). Artifact
semantic initialization 0.4114 s versus 4.7574 s in LM-16.
These are observed preparation times, not controlled speedups.

## Change

Opt-in RuntimeConfig.shared_backbone, default false.
LocalMLM owns a single AutoModelForMaskedLM and tokenizer.
Encoder.from_mlm borrows its pooler-free XLM-R base_model.
No extra model loading, semantic path does not compute vocabulary
logits. Same tokenizer, original span markers, hidden states,
mean pooling, persisted head and PLL algorithm. Both paths use
inference mode; base model frozen/eval. Same lazy model lifetime,
no changes to selectors, grammar or FAR fingerprint. In shared
mode a semantic-first request loads the MLM owner even if ranking
is not needed. Model parameter inventory counts distinct objects,
not actual CPU/MPS RSS, allocator overhead or peak memory.
Separate model configuration remains the baseline.

## Verify

    python scripts/run_tests.py --target tests/test_shared_backbone.py --target tests/test_arch05b.py --target tests/test_hybrid_runtime.py --target tests/test_context_encoder.py --output-dir outputs/arch05b3 --cache-dir .cache/regression
    python scripts/verify_shared_backbone.py
    python scripts/verify_hybrid_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --shared-backbone --reference outputs/hybrid-performance.json --output outputs/runtime-parity-arch05b3.json

32 targeted tests expected. No new dependencies or downloads.
Shared parity checks both pooling modes on 210 DEV records,
head only on original sentence embeddings, exact shape-constrained
decisions, MLM scores before/after borrowed encoder inference,
actual shared parameter identity and distinct parameter counts.
Separate and shared embedding timing is diagnostic, not an
independent warm benchmark. Retain original benchmark reference.
Runtime verification pending; do not enable shared by default
until both numerical and output parity pass.

    python scripts/normalize_hybrid.py --mode hybrid_spacy_pll --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --shared-backbone "Працюємо з 4 командами."

Next B.4: standalone runtime package, then configurable strategies.
No independent TEST or production accuracy claims.
