# Evaluation Report — Research/Experiments/runs/exp03_core_text_only_merged

- **Protocol:** `pre-test-protocol-v1.0` (dataset `4dcd6552`)
- **Split:** `core_text_only` (1100 records)
- **Bootstrap:** 10000 resamples, CI 95%, seed `42`

## Quality Metrics (EXP-02)

| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nemo_uk_deterministic_routed` | 1100 | 0.5636 | 0.5782 | 0.5636 | 0.0721 | 0.0355 | 0.0492 | 0 | 0 |
| `nemo_uk_hybrid_pll` | 1100 | 0.5564 | 0.5564 | 0.5564 | 0.0775 | 0.0414 | 0.0000 | 75 | 0 |
| `nemo_uk_hybrid_spacy_pll` | 1100 | 0.5636 | 0.5636 | 0.5636 | 0.0767 | 0.0411 | 0.0000 | 75 | 0 |
| `nemo_uk_hybrid_spacy_pll_none` | 1100 | 0.5564 | 0.5564 | 0.5564 | 0.0775 | 0.0414 | 0.0000 | 75 | 0 |
| `nemo_uk_rules` | 1100 | 0.5273 | 0.5273 | 0.5273 | 0.0894 | 0.0567 | 0.0000 | 160 | 0 |

## Computational Efficiency (EXP-04)

| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `nemo_uk_deterministic_routed` | 1.694 | 2.33 | 1.74 | 5.57 | 426.1 | 39129 | 620.2 |
| `nemo_uk_hybrid_pll` | 2.178 | 147.29 | 5.59 | 166.87 | 6.8 | 623 | 1833.0 |
| `nemo_uk_hybrid_spacy_pll` | 1.605 | 17.56 | 4.06 | 76.03 | 56.8 | 5217 | 1621.2 |
| `nemo_uk_hybrid_spacy_pll_none` | 2.371 | 146.46 | 5.66 | 169.36 | 6.8 | 627 | 2151.3 |
| `nemo_uk_rules` | 2.175 | 11.50 | 5.12 | 23.74 | 86.4 | 7936 | 1174.9 |

## Paired Comparisons & Equivalence (EXP-03 / EXP-04)

| Base → Candidate | ΔEM | 95% CI | Output Mismatches | Speedup | ΔT (%) |
| --- | ---: | :---: | ---: | ---: | ---: |
| `nemo_uk_deterministic_routed` → `nemo_uk_rules` | -0.0364 | [-0.0527, -0.0209] | 177 | 0.20x | -392.5% |
| `nemo_uk_rules` → `nemo_uk_hybrid_pll` | 0.0291 | [0.0200, 0.0391] | 88 | 0.08x | -1181.3% |
| `nemo_uk_hybrid_spacy_pll_none` → `nemo_uk_hybrid_spacy_pll` | 0.0073 | [0.0018, 0.0127] | 12 | 8.34x | 88.0% |
