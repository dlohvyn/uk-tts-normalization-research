# ARCH-05A — Reusable experimental runtime facade

LM-16 validated at d20f3e0 (Archive111.zip): 4/4 targeted tests
in 0.575 s. Four measured passes, 208 samples per mode, stable
outputs/decisions in all modes; grammar 70e2ba031e640e9c2afc.

| Mode | Exact /52 | Mean ms | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| deterministic_routed | 17 | 0.691 | 0.675 | 1.064 |
| rules | 12 | 4.249 | 1.682 | 17.473 |
| hybrid_pll | 43 | 117.225 | 91.719 | 391.397 |
| hybrid_spacy_pll | 44 | 38.537 | 16.973 | 154.041 |

MPS, spaCy CPU. Morphology 3.04x mean speedup, 67.1% lower
mean latency, 1886 -> 424 masked rows/pass (77.5% reduction).
35 semantic calls/pass in both hybrids, 29 parser calls and
177 -> 41 PLL calls. 320 -> 74 batches. Warm known-surface
DEV only; preparation excluded, no independent TEST.
Separate setup: semantic preparation 4.757 s, MLM load 0.349 s,
parser load 1.217 s, provenance including analysis 2.304 s.
No full regression report in archive.

## Scope

ARCH-05A adds a reusable scripts-level Python facade, not a new
installed NeMo backend or final package migration. Preserve four
validated strategies and existing Choice/reconstruction contracts.
Default rules; hybrid modes explicitly selected. Lazy local model
initialization, pinned model revision, same v0.2 TRAIN and logistic
head as LM-15/16 (trained once per instance, not per sentence).
No corpus prescan. Bounded LRU provenance cache, computed on first
eligible CARDINAL surface using existing feature relation; failures
fall back to unrestricted candidates as before. First unseen value
may be costly (feature-graph compilation); measure separately later.
No new relation, no FAR fingerprint change, no additional dependency.
Per-sentence fresh score/parse cache, no cross-sentence score reuse.
Sequential interface; not thread safe. Provider injection for testing.
JSON trace optional, model weights not downloaded unless explicitly
allowed. Existing selector failure handling unchanged; environment
or missing-model errors outside that handling may propagate.

## Run

    python scripts/run_tests.py --target tests/test_hybrid_runtime.py --output-dir outputs/arch05 --cache-dir .cache/regression
    python scripts/verify_hybrid_runtime.py --cache-dir .cache/regression
    python scripts/normalize_hybrid.py --mode hybrid_spacy_pll --cache-dir .cache/regression --json "Працюємо з 4 командами."

Parity requires outputs/hybrid-performance.json from LM-16.
Compare all 52 outputs and available decision signatures per mode,
exit nonzero on mismatch. Providers shared for initialization only,
empty provenance at start of each mode. No speed comparison from
parity timings (include lazy setup). Seven targeted unit tests,
local runtime verification pending. No independent TEST edits.

## Next

ARCH-05B: package/runtime ownership, persisted model-head artifact,
remove dependency on experiment scripts and training generator
during production startup; assess on-demand feature compilation and
model sharing. ARCH-06: configurable selection and hard/soft
morphology policies; new reviewed DEV required before policy tuning.
ARCH-07: multi-span handling. PROTECTED-01/02: approved validity
and KEEP policies. EVAL: independent dataset freeze, comparison,
ablation, cold/warm and unseen-surface evaluation.


## ARCH-05A validation and encoder loading fix

Archive11111.zip at 91555e7: runtime tests 7/7 in 0.490 s;
benchmark bookkeeping tests 4/4 in 0.448 s. All 208 outputs
and 156 non-deterministic decision signatures matched the supplied
LM-16-format reference (regenerated at 91555e7). Provenance:
7 misses, 22 hits, zero failures, 8.825 s total build time.
The archived reference is not the original d20f3e0 benchmark.

The XLM-RoBERTa MLM checkpoint lacks the optional pooler weights.
The encoder reads last_hidden_state and performs its own mean pooling.
Set add_pooling_layer=False on AutoModel only; keep pretrained
hidden states, MLM scorer, classifier and selection policy unchanged.
Do not hide unrelated checkpoint loading warnings.
See https://huggingface.co/docs/transformers/v4.57.1/model_doc/xlm-roberta .
One mocked loader regression test added; runtime parity recheck required.
No new dependency, weight download or encoder fine-tuning required.
On-demand provenance graph reuse and persisted semantic head remain
ARCH-05B work.
