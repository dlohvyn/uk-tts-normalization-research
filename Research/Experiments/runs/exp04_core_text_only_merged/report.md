# Evaluation Report — Research/Experiments/runs/exp04_core_text_only_merged

- **Protocol:** `pre-test-protocol-v1.0` (dataset `4dcd6552`)
- **Split:** `core_text_only` (1100 records)
- **Bootstrap:** 10000 resamples, CI 95%, seed `42`

## Quality Metrics (EXP-02)

| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemma_3_270m_uk_verbalizer` | 1100 | 0.4391 | 0.4436 | 0.4395 | 0.0899 | 0.0458 | 0.2273 | 0 | 1 |
| `identity` | 1100 | 0.2418 | 0.2418 | 0.2418 | 0.1715 | 0.1574 | 0.0000 | 0 | 0 |
| `lilnormalizer_uk_v10` | 1100 | 0.5155 | 0.5155 | 0.5155 | 0.0740 | 0.0345 | 0.1061 | 25 | 0 |
| `nemo_uk_deterministic_routed` | 1100 | 0.5636 | 0.5782 | 0.5636 | 0.0721 | 0.0355 | 0.0492 | 0 | 0 |
| `nemo_uk_hybrid_pll` | 1100 | 0.5564 | 0.5564 | 0.5564 | 0.0775 | 0.0414 | 0.0000 | 75 | 0 |
| `nemo_uk_hybrid_spacy_pll` | 1100 | 0.5636 | 0.5636 | 0.5636 | 0.0767 | 0.0411 | 0.0000 | 75 | 0 |
| `nemo_uk_hybrid_spacy_pll_h2d` | 1100 | 0.5636 | 0.5636 | 0.5636 | 0.0767 | 0.0411 | 0.0000 | 75 | 0 |
| `nemo_uk_hybrid_spacy_pll_h2e` | 1100 | 0.5636 | 0.5636 | 0.5636 | 0.0767 | 0.0411 | 0.0000 | 75 | 0 |
| `nemo_uk_rules` | 1100 | 0.5273 | 0.5273 | 0.5273 | 0.0894 | 0.0567 | 0.0000 | 160 | 0 |
| `rule_based` | 1100 | 0.7427 | 0.7427 | 0.7427 | 0.0464 | 0.0323 | 0.0000 | 133 | 0 |

## Computational Efficiency (EXP-04)

| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemma_3_270m_uk_verbalizer` | 0.773 | 522.33 | 456.92 | 988.13 | 1.9 | 177 | 473.2 |
| `identity` | 0.000 | 0.00 | 0.00 | 0.00 | 620770.4 | 57005907 | 28.4 |
| `lilnormalizer_uk_v10` | 0.368 | 41.76 | 37.57 | 81.83 | 23.9 | 2199 | 227.6 |
| `nemo_uk_deterministic_routed` | 1.694 | 2.33 | 1.74 | 5.57 | 426.1 | 39129 | 620.2 |
| `nemo_uk_hybrid_pll` | 2.178 | 147.29 | 5.59 | 166.87 | 6.8 | 623 | 1833.0 |
| `nemo_uk_hybrid_spacy_pll` | 1.605 | 17.56 | 4.06 | 76.03 | 56.8 | 5217 | 1621.2 |
| `nemo_uk_hybrid_spacy_pll_h2d` | 2.172 | 17.23 | 3.98 | 45.91 | 57.7 | 5297 | 1537.3 |
| `nemo_uk_hybrid_spacy_pll_h2e` | 2.142 | 16.98 | 4.00 | 45.92 | 58.6 | 5378 | 1689.3 |
| `nemo_uk_rules` | 2.175 | 11.50 | 5.12 | 23.74 | 86.4 | 7936 | 1174.9 |
| `rule_based` | 0.032 | 1.06 | 0.93 | 2.06 | 942.7 | 86570 | 37.4 |

## Paired Comparisons & Equivalence (EXP-03 / EXP-04)

| Base → Candidate | ΔEM | 95% CI | Output Mismatches | Speedup | ΔT (%) |
| --- | ---: | :---: | ---: | ---: | ---: |
| `identity` → `rule_based` | 0.5009 | [0.4718, 0.5309] | 653 | N/A | N/A |
| `identity` → `nemo_uk_deterministic_routed` | 0.3218 | [0.2927, 0.3509] | 767 | N/A | N/A |
| `identity` → `nemo_uk_rules` | 0.2855 | [0.2591, 0.3118] | 621 | N/A | N/A |
| `nemo_uk_deterministic_routed` → `nemo_uk_rules` | -0.0364 | [-0.0527, -0.0209] | 177 | 0.20x | -392.5% |
| `nemo_uk_rules` → `nemo_uk_hybrid_pll` | 0.0291 | [0.0200, 0.0391] | 88 | 0.08x | -1181.3% |
| `nemo_uk_hybrid_spacy_pll` → `nemo_uk_hybrid_spacy_pll_h2d` | 0.0000 | [0.0000, 0.0000] | 0 | 1.02x | 1.8% |
| `nemo_uk_hybrid_spacy_pll_h2d` → `nemo_uk_hybrid_spacy_pll_h2e` | 0.0000 | [0.0000, 0.0000] | 0 | 1.02x | 1.5% |
| `nemo_uk_hybrid_spacy_pll` → `lilnormalizer_uk_v10` | -0.0482 | [-0.0818, -0.0145] | 668 | 0.42x | -137.9% |
| `nemo_uk_hybrid_spacy_pll` → `gemma_3_270m_uk_verbalizer` | -0.1245 | [-0.1582, -0.0909] | 718 | 0.03x | -2875.0% |
