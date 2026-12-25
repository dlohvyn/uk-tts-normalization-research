# Evaluation Report — Research/Experiments/runs/exp04_core_opt_profiles

- **Protocol:** `pre-test-protocol-v1.0` (dataset `4dcd6552`)
- **Split:** `core_text_only` (1100 records)
- **Bootstrap:** 10000 resamples, CI 95%, seed `42`

## Quality Metrics (EXP-02)

| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nemo_uk_hybrid_spacy_pll_h2d` | 1100 | 0.5636 | 0.5636 | 0.5636 | 0.0767 | 0.0411 | 0.0000 | 75 | 0 |
| `nemo_uk_hybrid_spacy_pll_h2e` | 1100 | 0.5636 | 0.5636 | 0.5636 | 0.0767 | 0.0411 | 0.0000 | 75 | 0 |

## Computational Efficiency (EXP-04)

| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nemo_uk_hybrid_spacy_pll_h2d` | 2.172 | 17.23 | 3.98 | 45.91 | 57.7 | 5297 | 1537.3 |
| `nemo_uk_hybrid_spacy_pll_h2e` | 2.142 | 16.98 | 4.00 | 45.92 | 58.6 | 5378 | 1689.3 |

## Paired Comparisons & Equivalence (EXP-03 / EXP-04)

| Base → Candidate | ΔEM | 95% CI | Output Mismatches | Speedup | ΔT (%) |
| --- | ---: | :---: | ---: | ---: | ---: |
| `nemo_uk_hybrid_spacy_pll_h2d` → `nemo_uk_hybrid_spacy_pll_h2e` | 0.0000 | [0.0000, 0.0000] | 0 | 1.02x | 1.5% |
