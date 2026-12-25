# ARCH-05B.4 — Installable inference-only runtime (0.1.0)

## Validated parent

Archive3412.zip, ebc4948: 32/32 targeted tests in 1.775 s.
Shared encoder/MLM object and tokenizer identity confirmed.
210 original and 210 masked examples, both pooling outputs
exactly equal, original semantic decisions 210/210, three
MLM samples equal before/after. 208/208 outputs and 156/156
contextual decisions against original LM-16 d20f3e0.
Separate 219563306 parameters / 878253224 bytes; shared
110093354 / 440373416 bytes. Saves 109469952 parameters /
437879808 bytes (49.86%). Parameter inventory is not RSS.
MPS Torch 2.15.0, Transformers 4.57.6. Artifact v2 checksum
1c6a071c2314a1b28f14d18677db42c293e10464c080b78d8a3a167768068552.
Provenance 7 misses / 22 hits / 0 failures, 1.128826 s,
21 graphs / 74055 states, rewrite time 0.013086 s.
Shared encoder view creation 0.000784 s; MLM load timing
varied across runs; no cold start or latency improvement claim.

## Package boundary

runtime/pyproject.toml and src/uk_tn_runtime. Installed package
requires the existing patched NeMo 1.1.0 Ukrainian overlay and
Pynini; does NOT distribute/replace the overlay, model weights,
spaCy model, or trained head. Install into current working venv.
Optional hybrid and morphology dependency groups. Public facade:
HybridRuntime, RuntimeConfig, RuntimeResult, MODES. CLI uk-tn
or python -m uk_tn_runtime.cli. Rules default; shared backbone
default in hybrid modes; separate backbone optional. Hybrid
modes require explicit v2 head artifact, validated at provider
initialization; invalid/missing artifact fails before inference.
Lazy model loading, per-instance feature graphs and surface LRU,
sentence-local score cache; no training or evaluation imports.
No auto-training. No network model download by default. Same
selection policy, evidence rules, case filtering, PLL and exact
reconstruction. Existing scripts deliberately retained as frozen
experimental reference implementations during migration; package
is the new runtime ownership boundary, not a wholesale refactor
of old experiments. Follow-up ARCH-06 should change package only
and add parity gates; avoid diverging reference copies silently.
No grammar edits or FAR invalidation. No independent TEST claim.

## Run

    uv pip install -e ./runtime --no-deps
    python scripts/run_tests.py --target tests/test_packaged_runtime.py --output-dir outputs/arch05b4 --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json
    uk-tn --mode hybrid_spacy_pll --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --json "Працюємо з 4 командами."

Six targeted tests, including isolated import outside repository
working directory (python -I); full package runtime gate compares
all four strategies against original report. Use --separate-backbone
for reference comparison. Existing artifact and benchmark required.
No new runtime dependencies if current environment already works.
Editable install may need setuptools/build backend availability.
Local installation/test verification pending. If full historical
regression is run, install package first because new test imports it.

## Next

ARCH-06: configuration of semantic/morphology/ranking policies;
assess hard-filter risk on reviewed fresh DEV before changing
defaults. ARCH-07 multiple spans; PROTECTED-01 validity; independent
TEST and comparative EVAL. No model training during normalization.
