# Reproducible Experiment Runner (`EXP-02`, `EXP-03`, `EXP-04`)

Implements the locked protocol in [pre_test_protocol_v1.json](../Data/Specifications/pre_test_protocol_v1.json).

## Architecture

- **`metrics.py`** — pure-stdlib exact metrics (`EM`, `EM_norm`, `EM_alt`, Levenshtein `WER`/`CER`, span `P`/`R`/`F1`, `FPR_clean`, latency quantiles, throughput, speedup `S`/`Δ_T`, paired group bootstrap, `LilNormalizer-UK v10` 28-class mapping, SHA-256 verification).
- **`engine_worker.py`** — isolated single-engine child process measuring clean cold-init time, warmup/measured passes, and `Peak RSS` (MiB). Uses `tts_frontend` adapters when installed; falls back cleanly to direct `rule_based.core_normalizer()` on text-only splits only (refuses caller locks without `RuleBasedAdapter`).
- **`run_experiments.py`** — verifies dataset `SHA256SUMS` (32/32) and ordered ID-list digests, runs selected configs with interleaved block order (`seed=42`) and offline env (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`), writes blind JSONL predictions + passports, and invokes `evaluate.py`.
- **`evaluate.py`** — joins ground-truth references **after** inference and writes `report.json` + `report.md` (overall, cohort, `annotation_status`, lock preservation, span/class metrics where available, efficiency, paired bootstrap CIs, and `h1`/`h2d`/`h2e` output/decision equivalence).

## Quick Verification (No Extra Dependencies)

```bash
python3.13 -m unittest Research/Experiments/test_metrics.py
python3.13 Research/Experiments/run_experiments.py \
  --suite exp02 --split core_text_only --mode smoke --configs identity rule_based
```

## Full Locked Protocol Runs (`EXP-02` / `EXP-03` / `EXP-04`)

First load the in-repo environment variables (puts `/opt/homebrew/bin` on `PATH`, points `TTS_FRONTEND_*` at the checked-in submodules and `.models/` cache, and enforces offline Hugging Face execution):

```bash
source Research/Experiments/env.sh
# Override if your prepared venvs / FAR cache live outside this repo:
# export TTS_PY=/path/to/tts_frontend/.venv/bin/python
# export NEMO_PY=/path/to/nemo-uk/.venv/bin/python
# export NEMO_CACHE=/path/to/nemo-uk/.cache/regression

# EXP-02: Core TEST text-only (1,100)
"$TTS_PY" Research/Experiments/run_experiments.py \
  --suite exp02 --split core_text_only --mode full --threads 1 --device cpu

# EXP-02: Core TEST metadata-aware (50 KEEP controls; skips engines without lock support)
"$TTS_PY" Research/Experiments/run_experiments.py \
  --suite exp02 --split core_metadata_aware --mode full --threads 1 --device cpu

# EXP-02: Extension TEST (735)
"$TTS_PY" Research/Experiments/run_experiments.py \
  --suite exp02 --split extension_test --mode full --threads 1 --device cpu

# EXP-03: Controlled NeMo-UK ablations (deterministic_routed/rules/hybrid_pll/hybrid_spacy_pll none vs hard)
"$TTS_PY" Research/Experiments/run_experiments.py \
  --suite exp03 --split core_text_only --mode full --threads 1 --device cpu

# EXP-04: Computational efficiency & h1/h2d/h2e equivalence
"$TTS_PY" Research/Experiments/run_experiments.py \
  --suite exp04 --split core_text_only --mode full --threads 1 --device cpu
```

> **Note:** On `extension_test`, `EM` is evaluated against `targets[0]`. `EM_alt` excludes the 10 records with ≥2 multi-target spans rather than computing an unverified Cartesian product; inspect `em_alt_skipped_ge2_multi` in `report.json`.
> **Note:** Generated `runs/` artifacts are raw measurements; keep them out of manuscript edits until reviewed and summarized into `Chapter_4` (`4.4`–`4.6`).
