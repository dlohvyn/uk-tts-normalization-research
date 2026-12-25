# Research Components & Resource Inventory

This directory organizes the software architectures, author-developed and adapted normalization methods, specifications, benchmark dataset, external model references, and reproducible experiments of the dissertation research.

## Directory Structure

| Directory | Purpose |
| --- | --- |
| [`Architecture/`](Architecture/) | Modular TTS frontend architecture specification |
| [`Methods/Own/`](Methods/Own/) | Author-developed methods (`UK-Rule-Based-TN`, `UK-Custom-Cascade-TN`) and author-adapted `NeMo-UK` |
| [`Methods/External/`](Methods/External/) | Documentation cards and SHA-256 lockfile (`models.lock.json`) for third-party open-source tools and models |
| [`Data/Specifications/`](Data/Specifications/) | Formal normalization specifications (`Standard Core`, `Standard Extension`) and locked evaluation protocol |
| [`Data/Datasets/uk-tn-spelling-dataset/`](Data/Datasets/uk-tn-spelling-dataset/) | Versioned benchmark dataset snapshot with `SHA256SUMS` (32 files) |
| [`Experiments/`](Experiments/) | Blind evaluation harness, metrics, paired bootstrap, figure generators, and raw `EXP-01` – `EXP-07` reports |

## Component Inventory

| Component | Origin / Category | Location | Version / Pinned Revision | Research Role |
| --- | --- | --- | --- | --- |
| **TTS Frontend Toolkit** | Own architecture & library | [`../Code/tts_frontend/`](../Code/tts_frontend/) | `v0.2.0` | Modular contract-driven pipeline, `TextDocument`, registries, TTS adapters |
| **UK-TN-Spelling-Dataset** | Own dataset & specs | [`Data/Datasets/uk-tn-spelling-dataset/`](Data/Datasets/uk-tn-spelling-dataset/) | `standard-extension-test-v1.0.0` (`4dcd6552`) | Benchmark splits (`Core TEST`, `Extension TEST`, `DEV`) and `Standard Core/Extension` |
| **NeMo-UK** | Author adaptation of NVIDIA NeMo | [`Methods/Own/nemo-uk/`](Methods/Own/nemo-uk/) | `v1.2.0` (`35b281b9`) | Primary hybrid WFST + contextual selection method (`h1`/`h2d`/`h2e`) |
| **UK-Rule-Based-TN** | Own deterministic method | [`Methods/Own/uk-rule-based-tn/`](Methods/Own/uk-rule-based-tn/) | `v0.6.0` (`7991a515`) | Transparent Core-profile deterministic baseline (41 rules, 23 JSON resources) |
| **UK-Custom-Cascade-TN** | Own experimental prototype | [`Methods/Own/uk-custom-cascade-tn/`](Methods/Own/uk-custom-cascade-tn/) | `v0.1.0` (`ba599736`) | Compositional DAG candidate detector and 5-contract experimental cascade |
| **LilNormalizer-UK (v10)** | External neural model (`skypro1111`) | [`Methods/External/lilnormalizer-uk.md`](Methods/External/lilnormalizer-uk.md) | Code `f3a08739` / Weights `fa5345a6` | Third-party compact distilled span-based normalizer (ONNX FP32) |
| **Gemma-3-270M-UK-Verbalizer** | External neural model (`skypro1111`) | [`Methods/External/gemma-3-270m-uk-verbalizer.md`](Methods/External/gemma-3-270m-uk-verbalizer.md) | `6771e190` | Third-party autoregressive normalizer (GGUF F16 via `llama.cpp`) |
| **M2M100-UKR-Verbalization** | External neural model (`skypro1111`) | [`Methods/External/m2m100-ukr-verbalization.md`](Methods/External/m2m100-ukr-verbalization.md) | `bcb61713` | Reserve reference model (excluded from single-thread CPU suite) |
| **LilStressor-UK (v17)** | External neural stress model (`skypro1111`) | [`Methods/External/lilstressor-uk.md`](Methods/External/lilstressor-uk.md) | Code `3d395289` / Weights `9c73870b` | Third-party contextual lexical stress model (ONNX FP32) |
| **Ukrainian Word Stress** | External dictionary tool (`lang-uk`) | [`Methods/External/ukrainian-word-stress.md`](Methods/External/ukrainian-word-stress.md) | `541d33ed` | Third-party dictionary stress baseline (`OnAmbiguity.Skip`) |
| **Ukrainian TTS Preprocessing** | External phonemizer (`lang-uk`) | [`Methods/External/ukrainian-tts-preprocessing.md`](Methods/External/ukrainian-tts-preprocessing.md) | `f090a78a` | Third-party rule-based Ukrainian G2P (`UkrainianPhonemizer`) |
| **Phonemizer / eSpeak NG** | External phonemization library | [`Methods/External/phonemizer.md`](Methods/External/phonemizer.md) | `v3.6.0` (`7fcf1b46`) | Third-party multilingual G2P baseline |
| **Stanza** | External NLP toolkit | [`Methods/External/stanza.md`](Methods/External/stanza.md) | `v1.15.1` (`53d604d0`) | Third-party sentence/token segmentation component |
| **Lingua / fastText** | External LID libraries | [`Methods/External/lingua-py.md`](Methods/External/lingua-py.md), [`fasttext.md`](Methods/External/fasttext.md) | `v2.2.0` (`754ce211`) / `1142dc4c` | Third-party language identification adapters |

External repositories are pinned in [`../third_party_manifest.json`](../third_party_manifest.json) and can be cloned locally via [`../scripts/fetch_external.sh`](../scripts/fetch_external.sh). Pretrained neural weight checksums are recorded in [`Methods/External/models.lock.json`](Methods/External/models.lock.json).
