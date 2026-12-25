# Evaluation Report — Research/Experiments/runs/exp02_extension_test_merged

- **Protocol:** `pre-test-protocol-v1.0` (dataset `4dcd6552`)
- **Split:** `extension_test` (735 records)
- **Bootstrap:** 10000 resamples, CI 95%, seed `42`

## Quality Metrics (EXP-02)

| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemma_3_270m_uk_verbalizer` | 735 | 0.2667 | 0.2667 | 0.2717 | 0.2152 | 0.1221 | 0.2951 | 0 | 0 |
| `identity` | 735 | 0.0830 | 0.0830 | 0.0841 | 0.5008 | 0.4456 | 0.0000 | 0 | 0 |
| `lilnormalizer_uk_v10` | 735 | 0.2830 | 0.2830 | 0.2869 | 0.2095 | 0.1125 | 0.2951 | 11 | 0 |
| `nemo_uk_deterministic_routed` | 735 | 0.1497 | 0.1497 | 0.1517 | 0.4264 | 0.3560 | 0.0000 | 0 | 0 |
| `nemo_uk_hybrid_pll` | 735 | 0.1333 | 0.1333 | 0.1352 | 0.4491 | 0.3808 | 0.0000 | 93 | 0 |
| `nemo_uk_hybrid_spacy_pll` | 735 | 0.1347 | 0.1347 | 0.1366 | 0.4466 | 0.3801 | 0.0000 | 93 | 0 |
| `nemo_uk_rules` | 735 | 0.1224 | 0.1224 | 0.1241 | 0.4626 | 0.4021 | 0.0000 | 192 | 0 |
| `rule_based` | 735 | 0.1510 | 0.1510 | 0.1531 | 0.4262 | 0.3517 | 0.0000 | 412 | 0 |

## Computational Efficiency (EXP-04)

| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemma_3_270m_uk_verbalizer` | 0.975 | 525.13 | 493.33 | 789.92 | 1.9 | 110 | 466.7 |
| `identity` | 0.000 | 0.00 | 0.00 | 0.00 | 387266.7 | 22326582 | 26.9 |
| `lilnormalizer_uk_v10` | 0.341 | 56.08 | 49.11 | 115.70 | 17.8 | 1029 | 305.9 |
| `nemo_uk_deterministic_routed` | 2.339 | 3.72 | 1.87 | 4.62 | 267.2 | 15402 | 618.0 |
| `nemo_uk_hybrid_pll` | 1.565 | 188.36 | 3.83 | 911.31 | 5.3 | 308 | 1742.2 |
| `nemo_uk_hybrid_spacy_pll` | 2.506 | 56.07 | 3.68 | 56.06 | 17.8 | 1026 | 1526.0 |
| `nemo_uk_rules` | 1.552 | 5.02 | 2.18 | 8.28 | 197.7 | 11400 | 626.6 |
| `rule_based` | 0.048 | 1.69 | 1.14 | 2.19 | 588.6 | 33936 | 35.7 |

## Paired Comparisons & Equivalence (EXP-03 / EXP-04)

| Base → Candidate | ΔEM | 95% CI | Output Mismatches | Speedup | ΔT (%) |
| --- | ---: | :---: | ---: | ---: | ---: |
| `identity` → `rule_based` | 0.0680 | [0.0503, 0.0871] | 277 | N/A | N/A |
| `identity` → `nemo_uk_deterministic_routed` | 0.0667 | [0.0490, 0.0857] | 294 | N/A | N/A |
| `identity` → `nemo_uk_rules` | 0.0395 | [0.0259, 0.0544] | 163 | N/A | N/A |
| `nemo_uk_deterministic_routed` → `nemo_uk_rules` | -0.0272 | [-0.0395, -0.0163] | 192 | 0.74x | -34.9% |
| `nemo_uk_rules` → `nemo_uk_hybrid_pll` | 0.0109 | [0.0041, 0.0190] | 100 | 0.03x | -3651.8% |
| `nemo_uk_hybrid_spacy_pll` → `lilnormalizer_uk_v10` | 0.1483 | [0.1143, 0.1823] | 672 | 1.00x | -0.0% |
| `nemo_uk_hybrid_spacy_pll` → `gemma_3_270m_uk_verbalizer` | 0.1320 | [0.0993, 0.1660] | 671 | 0.11x | -836.5% |
