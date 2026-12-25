# Evaluation Report — /Volumes/External/research/dissertation/Research/Experiments/runs/exp02_core_metadata_aware_full_20261224_083117

- **Protocol:** `pre-test-protocol-v1.0` (dataset `4dcd6552`)
- **Split:** `core_metadata_aware` (50 records)
- **Bootstrap:** 10000 resamples, CI 95%, seed `42`

## Quality Metrics (EXP-02)

| Config | N | EM | EM_norm | EM_alt | WER | CER | FPR_clean | Partial | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `identity` | 50 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | N/A | 0 | 0 |
| `lilnormalizer_uk_v10` | 50 | 0.9800 | 0.9800 | 0.9800 | 0.0028 | 0.0004 | N/A | 0 | 0 |
| `nemo_uk_hybrid_pll` | 50 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | N/A | 0 | 0 |
| `nemo_uk_hybrid_spacy_pll` | 50 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | N/A | 0 | 0 |
| `nemo_uk_rules` | 50 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | N/A | 0 | 0 |
| `rule_based` | 50 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | N/A | 0 | 0 |

## Lock Preservation (metadata-aware)

| Config | Records Preserved | Record Rate | Spans Preserved | Span Rate |
| --- | ---: | ---: | ---: | ---: |
| `identity` | 50/50 | 1.0000 | 50/50 | 1.0000 |
| `lilnormalizer_uk_v10` | 50/50 | 1.0000 | 50/50 | 1.0000 |
| `nemo_uk_hybrid_pll` | 50/50 | 1.0000 | 50/50 | 1.0000 |
| `nemo_uk_hybrid_spacy_pll` | 50/50 | 1.0000 | 50/50 | 1.0000 |
| `nemo_uk_rules` | 50/50 | 1.0000 | 50/50 | 1.0000 |
| `rule_based` | 50/50 | 1.0000 | 50/50 | 1.0000 |

## Computational Efficiency (EXP-04)

| Config | Init (s) | Mean (ms) | Median (ms) | P95 (ms) | Q_rec (/s) | Q_char (/s) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `identity` | 0.000 | 0.00 | 0.00 | 0.00 | 721229.3 | 32484168 | 25.9 |
| `lilnormalizer_uk_v10` | 0.265 | 25.23 | 19.08 | 45.89 | 39.6 | 1785 | 137.5 |
| `nemo_uk_hybrid_pll` | 1.663 | 4.70 | 2.33 | 7.65 | 210.6 | 9485 | 626.6 |
| `nemo_uk_hybrid_spacy_pll` | 1.577 | 4.73 | 2.36 | 7.70 | 209.4 | 9429 | 626.4 |
| `nemo_uk_rules` | 1.555 | 4.64 | 2.30 | 7.65 | 213.9 | 9634 | 630.2 |
| `rule_based` | 0.023 | 0.74 | 0.68 | 1.05 | 1339.5 | 60333 | 34.8 |

## Paired Comparisons & Equivalence (EXP-03 / EXP-04)

| Base → Candidate | ΔEM | 95% CI | Output Mismatches | Speedup | ΔT (%) |
| --- | ---: | :---: | ---: | ---: | ---: |
| `identity` → `rule_based` | 0.0000 | [0.0000, 0.0000] | 0 | N/A | N/A |
| `identity` → `nemo_uk_rules` | 0.0000 | [0.0000, 0.0000] | 0 | N/A | N/A |
| `nemo_uk_rules` → `nemo_uk_hybrid_pll` | 0.0000 | [0.0000, 0.0000] | 0 | 0.99x | -1.3% |
| `nemo_uk_hybrid_spacy_pll` → `lilnormalizer_uk_v10` | -0.0200 | [-0.0600, 0.0000] | 1 | 0.19x | -433.2% |
