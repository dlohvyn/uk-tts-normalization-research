# Evaluation Report — Research/Experiments/runs/exp03_core_spacy_none

- **Protocol:** `pre-test-protocol-v1.0` (dataset `4dcd6552`)
- **Split:** `core_text_only` (1100 records)
- **Bootstrap:** 10000 resamples, CI 95%, seed `42`

## Quality Metrics (EXP-02)

| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nemo_uk_hybrid_spacy_pll_none` | 1100 | 0.5564 | 0.5564 | 0.5564 | 0.0775 | 0.0414 | 0.0000 | 75 | 0 |

## Computational Efficiency (EXP-04)

| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nemo_uk_hybrid_spacy_pll_none` | 2.371 | 146.46 | 5.66 | 169.36 | 6.8 | 627 | 2151.3 |
