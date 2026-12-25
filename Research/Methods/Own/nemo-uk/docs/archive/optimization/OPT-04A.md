# OPT-04A — Masked-position-only MLM projection

Experimental H2a adapter, no change to frozen runtime files or grammar.
Preserve v1.0.0 H1, installed runtime identity and saved quality artifacts.
Use the same XLM-R model revision, tokenizer, mask positions, all vocabulary
IDs, full sentence PLL, target tokens, batch size and float log-softmax.
The experiment copies LocalMLM.score from frozen v1.0.0 and changes only
the projection site plus workload counters. Standard XLMRobertaForMaskedLM
and XLMRobertaLMHead in eval mode required; reject unsupported models.
No model download, no re-training, no reduced vocabulary or approximated PLL.
Same backbone for semantic provider and scorer as H1.

Compare backbone last_hidden_state indexed at one masked position per
row, then lm_head, against full sequence projection. This avoids computing
the vocabulary logits for unmasked positions; attention and full backbone
cost remain. Logical projected positions and logit element counts are
reported, not physical peak allocation.

## Qualification

    python archive/tests/test_opt04a.py
    python tests/test_opt11.py ComparisonTests
    python archive/scripts/compare_opt04a.py --cache-dir .cache/strict --repeats 3

Run on research/nemo-opt-01-profiling, existing local DEV bundle.
The archive checks tiny random XLM-R CPU equivalence. Four shared comparison tests now run in the active suite. Neither command downloads a model.
Two independent processes, same installed runtime/head/model/device.
Both explicitly preload model, run a validation/warm-up pass, then three
seeded warm passes over 185 sentences (555 calls per variant).
All 185 H1 outputs must match saved quality predictions. H2a must match
H1 output, decisions, candidate ranking, abstention, trace and realization
fingerprints; compare actual scorer request inventory and each PLL,
mean_PLL, span_mean_PLL value with absolute tolerance 0.001, token counts
exact. Require at least one compared score, no scorer errors, identical
physical masked rows and forward batch counts. No numeric score rounding
in the selector. Gate failure writes report and exits nonzero.
Hashes only for candidate request and decision/text identity; no raw
input/reference text exported. No reference annotations opened.

Report overall latency, PLL-request subset latency, forward batches,
masked rows, logical projection work, host RSS and MPS/CUDA snapshots.
Compare fresh-process results, not OPT-01 instrumented latencies.
Use --reverse for second process order if needed. MPS snapshots are
not peak accelerator allocation; logical logits reduction does not
prove same percentage physical memory or speed reduction.
Only CAL; known PLL workload is narrow. Broader format/length and
near-tie qualification plus repeat process trials needed before
integrating into a production runtime. No TEST access.
Local test/benchmark execution pending.

## Researcher-reported result

OPT04A_DEV_EQUIVALENT, MPS, 185/185 frozen output matches,
zero decision/rank or scorer inventory mismatches, errors or
score failures. 20 score pairs, max absolute PLL 0.000147656,
mean PLL 0.0000144492, span mean PLL 0.0000362396; tolerance 0.001.
555 warm calls/variant, 570 masked rows and 93 forward batches each.
H1 -> H2a median 3.897125 -> 3.824250 ms; mean 11.606940 ->
11.428638 ms; p95 44.482333 -> 43.759375 ms; nine PLL-dependent
calls mean 206.820866 -> 200.542977 ms.
Peak host RSS 1483390976 -> 1198702592 bytes (-19.19%).
MPS current 440804096 and driver 1093271552 bytes after warm for both.
Logical projected positions 7380 -> 570; logit elements
230802120 -> 17826180 (-92.28%). Not a measured allocation size.
Small latency difference needs independent process repeats;
memory peak includes validation and setup. Narrow CAL PLL coverage.
Retain H2a as DEV-qualified candidate; no production integration.
Raw reports and latest test count not independently checked.
