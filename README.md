# Ukrainian TTS Text Preprocessing & Normalization Research (`uk-tts-normalization-research`)

Companion software, specifications, benchmark dataset, and reproducible experimental results for the PhD dissertation:

> **Title (UK):** *Технології та засоби створення програмного забезпечення системи опрацьовування даних текстової інформації та сигналів*
> **Title (EN):** *Technologies and Tools for Software Development of a Textual Information and Signal Processing System*
> **Author:** Danyil Lohvyn (Даниіл Анатолійович Логвин), Oles Honchar Dnipro National University, Specialty `121 Software Engineering` (`УДК 004.41:004.91:004.93`), 2026.

---

## Authorship & Component Origin

This repository explicitly distinguishes **independently developed software and data**, **author-adapted open-source frameworks**, and **third-party open-source tools/models** (not authored or retrained here; analyzed architecturally, mapped across taxonomies, and integrated via reproducible adapters for blind comparative evaluation).

| Component | Path | Version / Snapshot | Origin | License |
| --- | --- | --- | --- | --- |
| **TTS Frontend Toolkit** | [`Code/tts_frontend/`](Code/tts_frontend/) | `v0.2.0` | **Own development** (modular pipeline, `TextDocument`, contracts, registries, TTS output adapters) | MIT |
| **Standard Core & Extension Specs** | [`Research/Data/Specifications/`](Research/Data/Specifications/) | `v1.0.0` | **Own development** (13 Core classes / 192 matrix items; 18 Extension classes / 61 scenarios; locked evaluation protocol) | CC BY 4.0 |
| **UK-TN-Spelling-Dataset** | [`Research/Data/Datasets/uk-tn-spelling-dataset/`](Research/Data/Datasets/uk-tn-spelling-dataset/) | `standard-extension-test-v1.0.0` | **Own development** (curated & annotated splits; 32/32 SHA-256 verified) | CC BY 4.0 + source terms (see [`LICENSE.md`](Research/Data/Datasets/uk-tn-spelling-dataset/LICENSE.md)) |
| **UK-Rule-Based-TN** | [`Research/Methods/Own/uk-rule-based-tn/`](Research/Methods/Own/uk-rule-based-tn/) | `v0.6.0` | **Own development** (deterministic engine: 41 rules, 23 declarative JSON resources) | MIT |
| **UK-Custom-Cascade-TN** | [`Research/Methods/Own/uk-custom-cascade-tn/`](Research/Methods/Own/uk-custom-cascade-tn/) | `v0.1.0` | **Own prototype** (compositional DAG candidate detector + 5-contract experimental cascade) | MIT |
| **NeMo-UK** | [`Research/Methods/Own/nemo-uk/`](Research/Methods/Own/nemo-uk/) | `v1.2.0` | **Author adaptation** of [NVIDIA NeMo Text Processing](https://github.com/NVIDIA/NeMo-text-processing) (58 Ukrainian WFST grammar files, 34 TSV dictionaries, 4 modes, `locks`, semantic head, `spaCy` pre-filtering, `h1 → h2d → h2e` optimizations) | Apache-2.0 |
| **Experiments & Benchmark Harness** | [`Research/Experiments/`](Research/Experiments/) | `EXP-01` – `EXP-07` | **Own development** (blind runner, pure-stdlib metrics, paired group bootstrap, figure generators, raw JSON reports) | MIT |
| **External Neural & Linguistic Models** | [`third_party_manifest.json`](third_party_manifest.json) | Pinned commits & SHA-256 | **Third-party open-source** (`LilNormalizer-UK`, `Gemma-3-270M-UK-Verbalizer`, `LilStressor-UK`, `Ukrainian Word Stress`, `UkrainianPhonemizer`, `Phonemizer/eSpeak NG`, `Stanza`, `spaCy`, `fastText`, `Lingua`, `xlm-roberta-base-uk`, `HolosTTS`, `ipa-uk`, `Piper`, `MMS-TTS-UKR`, `Whisper-small`) | Upstream licenses |

---

## Repository Structure

```text
uk-tts-normalization-research/
├── README.md                                        # Project overview, authorship map, reproduction guide
├── LICENSE                                          # Root MIT license & per-component license summary
├── third_party_manifest.json                        # Exact pinned upstream commits for all external dependencies
├── scripts/
│   └── fetch_external.sh                            # Reproducible downloader for pinned external repositories
├── Code/
│   └── tts_frontend/                                # Modular TTS Frontend Toolkit Python library (242 automated tests)
└── Research/
    ├── README.md                                    # Research inventory & cross-reference guide
    ├── Architecture/                                # Architectural specifications
    ├── Data/
    │   ├── Specifications/                          # Standard Core, Standard Extension, locked protocol JSON
    │   └── Datasets/uk-tn-spelling-dataset/         # Versioned dataset snapshot + SHA256SUMS (32 files)
    ├── Methods/
    │   ├── Own/                                     # uk-rule-based-tn, uk-custom-cascade-tn, nemo-uk + docs
    │   └── External/                                # External model cards & models.lock.json (SHA-256 digests)
    └── Experiments/                                 # Evaluation harness, figure scripts, Exp 01–07 reports & audio samples
```

> **Why third-party repositories and large binary caches are not stored directly in Git:**
> To respect upstream authorship/licenses and keep the repository lightweight (~47 MiB), third-party repositories and pretrained model weights (ONNX/GGUF/Safetensors) are pinned in [`third_party_manifest.json`](third_party_manifest.json) and [`Research/Methods/External/models.lock.json`](Research/Methods/External/models.lock.json), and compiled WFST `.far` caches are generated locally on first run.

---

## Headline Experimental Findings (Apple M1 Pro, CPU, 1 Thread)

| Method | Origin | Core TEST `EM` / `EM_apos` | Extension TEST `EM` / `EM_apos` | `FPR_clean` (Core / Ext, apos) | Mean Latency / Peak RSS |
| --- | --- | ---: | ---: | ---: | ---: |
| **UK-Rule-Based-TN** | Own | **0.743 / 0.743** | 0.151 / 0.151 | **0 / 0** | **1.06 ms / 37.4 MiB** |
| **NeMo-UK `det_routed`** | Adapted | 0.564 / 0.564 | 0.150 / 0.150 | 0.049 / 0 | 2.33 ms / 620.2 MiB |
| **NeMo-UK `hybrid_spacy_pll` (`h2e`)** | Adapted | 0.564 / 0.564 | 0.135* / 0.135* | **0 / 0** | 16.98 ms / 1,689.3 MiB |
| **LilNormalizer-UK (v10, ONNX)** | Third-party | 0.515 / 0.700 | **0.283 / 0.427** | 0.027 / **0** | 41.76 ms / 227.6 MiB |
| **Gemma-3-270M-UK (GGUF F16)** | Third-party | 0.439 / 0.599 | 0.267 / 0.378 | 0.167 / 0.066 | 522.33 ms / 473.2 MiB |

*\*Extension TEST reported for baseline profile `h1`.*

- **Compositional DAG detector (`EXP-01`):** `R = 0.932` (`ALL`) on natural positive Core TEST with `1.14%` false-positive rate on negative records (`0/50` on controls).
- **NeMo-UK ablations & optimizations (`EXP-03`, `EXP-04`):** `rules → hybrid_pll` yields `+32 / −0` monotonic gains (`50/50` protected `locks`); hard `spaCy` pre-filtering yields `+9 / −1`, `8.34×` speedup (`−88.0%`), and `−530.1 MiB` RSS; `h1 → h2d → h2e` cuts P95 latency by `39.6%` with `0 / 1,100` text or decision discrepancies.
- **Signal-level TTS evaluation (`EXP-07`, HolosTTS, Piper, MMS-TTS-UKR):** Integrating the frontend and output adapters reduces back-transcription `ASR-CER_tn` on Core positives by **`2.91–3.45×`** for the best configuration per engine (`2.19–3.45×` across all evaluated normalizers) and eliminates `55/55` HolosTTS ONNX Runtime crashes via a 10-line IPA adapter.

---

## Quick Start & Verification

### 1. Verify Dataset Integrity (32 / 32 SHA-256 Checksums)
```bash
(cd Research/Data/Datasets/uk-tn-spelling-dataset && shasum -a 256 -c SHA256SUMS)
```

### 2. Run Pure-Python Core Tests (No External Downloads Needed)
```bash
# TTS Frontend Toolkit unit & contract tests (Python 3.13)
cd Code/tts_frontend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest

# Experiment metric unit tests & smoke benchmark (Identity + UK-Rule-Based-TN)
cd ../..
python3 -m unittest Research/Experiments/test_metrics.py
python3 Research/Experiments/run_experiments.py \
  --suite exp02 --split core_text_only --mode smoke --configs identity rule_based
```

### 3. Fetch Pinned Third-Party Repositories (Optional, for Full Benchmark Reproduction)
```bash
# Code repositories only (fast, lightweight)
./scripts/fetch_external.sh --code-only

# All 12 repositories including HuggingFace model repos (requires git-lfs)
./scripts/fetch_external.sh --all
```

After setting up virtual environments (`Code/tts_frontend/.venv` and optionally `Research/Methods/Own/nemo-uk/.venv` via `./setup.sh --hybrid`), load the experiment environment:
```bash
source Research/Experiments/env.sh
```
See [`Research/Experiments/README.md`](Research/Experiments/README.md) for the complete `EXP-01` – `EXP-07` commands.

---

## Licensing

- **Original code** (`Code/tts_frontend`, `Research/Methods/Own/uk-rule-based-tn`, `Research/Methods/Own/uk-custom-cascade-tn`, `Research/Experiments`): **MIT License** (see [`LICENSE`](LICENSE)).
- **`Research/Methods/Own/nemo-uk`**: **Apache License 2.0** (see [`Research/Methods/Own/nemo-uk/LICENSE`](Research/Methods/Own/nemo-uk/LICENSE)), retaining upstream NVIDIA NeMo Text Processing notices.
- **`Research/Data/Datasets/uk-tn-spelling-dataset`**: **CC BY 4.0** for original specifications and annotations, alongside upstream corpus licenses (ParlaMint-UA 5.0, Verkhovna Rada of Ukraine laws, Ukrainian Wikipedia CC BY-SA 4.0; see [`LICENSE.md`](Research/Data/Datasets/uk-tn-spelling-dataset/LICENSE.md)).
- **Third-party repositories & models**: governed by their respective upstream licenses listed in [`third_party_manifest.json`](third_party_manifest.json) and [`Research/Methods/External/models.lock.json`](Research/Methods/External/models.lock.json).

---

## Citation

```bibtex
@phdthesis{lohvyn2026uk_tts_frontend,
  author  = {Lohvyn, Danyil},
  title   = {Technologies and Tools for Software Development of a Textual Information and Signal Processing System},
  school  = {Oles Honchar Dnipro National University},
  year    = {2026},
  url     = {https://github.com/dlohvyn/uk-tts-normalization-research}
}
```
