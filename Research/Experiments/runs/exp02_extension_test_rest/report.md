# Evaluation Report — Research/Experiments/runs/exp02_extension_test_rest

- **Protocol:** `pre-test-protocol-v1.0` (dataset `4dcd6552`)
- **Split:** `extension_test` (735 records)
- **Bootstrap:** 10000 resamples, CI 95%, seed `42`

## Quality Metrics (EXP-02)

| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemma_3_270m_uk_verbalizer` | 735 | 0.2667 | 0.2667 | 0.2717 | 0.2152 | 0.1221 | 0.2951 | 0 | 0 |
| `identity` | 735 | 0.0830 | 0.0830 | 0.0841 | 0.5008 | 0.4456 | 0.0000 | 0 | 0 |
| `nemo_uk_deterministic_routed` | 735 | 0.1497 | 0.1497 | 0.1517 | 0.4264 | 0.3560 | 0.0000 | 0 | 0 |
| `nemo_uk_hybrid_spacy_pll` | 735 | 0.1347 | 0.1347 | 0.1366 | 0.4466 | 0.3801 | 0.0000 | 93 | 0 |
| `rule_based` | 735 | 0.1510 | 0.1510 | 0.1531 | 0.4262 | 0.3517 | 0.0000 | 412 | 0 |

## Computational Efficiency (EXP-04)

| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemma_3_270m_uk_verbalizer` | 0.975 | 525.13 | 493.33 | 789.92 | 1.9 | 110 | 466.7 |
| `identity` | 0.000 | 0.00 | 0.00 | 0.00 | 387266.7 | 22326582 | 26.9 |
| `nemo_uk_deterministic_routed` | 2.339 | 3.72 | 1.87 | 4.62 | 267.2 | 15402 | 618.0 |
| `nemo_uk_hybrid_spacy_pll` | 2.506 | 56.07 | 3.68 | 56.06 | 17.8 | 1026 | 1526.0 |
| `rule_based` | 0.048 | 1.69 | 1.14 | 2.19 | 588.6 | 33936 | 35.7 |

## Paired Comparisons & Equivalence (EXP-03 / EXP-04)

| Base → Candidate | ΔEM | 95% CI | Output Mismatches | Speedup | ΔT (%) |
| --- | ---: | :---: | ---: | ---: | ---: |
| `identity` → `rule_based` | 0.0680 | [0.0503, 0.0871] | 277 | N/A | N/A |
| `identity` → `nemo_uk_deterministic_routed` | 0.0667 | [0.0490, 0.0857] | 294 | N/A | N/A |
| `nemo_uk_hybrid_spacy_pll` → `gemma_3_270m_uk_verbalizer` | 0.1320 | [0.0993, 0.1660] | 671 | 0.11x | -836.5% |
