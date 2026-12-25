# OPT-05A — Sentence-only semantic pooling

H2d = H2c + omit unused span_mean vector in the semantic encoder.
Frozen LocalProviders.semantic uses only x["sentence_mean"].
Keep original marked input (including span markers), offsets,
tokenization, attention, target alignment validation, sequence budget,
batch size, hidden-state precision, sentence mean, and semantic head.
Skip target mean computation and its device-to-host NumPy transfer.
Keep token counts. No shared unmarked sentence representation,
semantic caching, score approximation or model changes.
Dedicated script-only experiment temporarily patches Encoder.encode
in H2d worker. H2c and H2d both use prior qualified optimizations.
No public runtime/grammar edits; same frozen identity.

    python archive/tests/test_opt05a.py
    python archive/scripts/compare_opt05a.py --cache-dir .cache/strict --repeats 3

Four tests using synthetic tensors; no model download. Compare
sentence vectors exactly and verify target/budget rejection.
Two fresh processes, same 185 CAL inputs; full initial/final
analysis, decision, output and semantic score digests (exact).
Require positive semantic calls and equal neural, cache and path
workload. Count successful encoder rows and pooled vectors; two
vectors -> one per row. Warm/initially-empty probe cache tracks,
555 calls per variant per track. Encoder wall time and full request
latency reported. Logical vector counts not GPU kernel measurements.
No reference data or TEST read. Local execution pending.

## Researcher-reported results

OPT05A_DEV_EQUIVALENT. 185/185 frozen outputs, identical exact
semantic scores, decisions and analysis. 555 warm calls each.
Encoder calls 60 both, pooled vectors 120 -> 60, encoder seconds
1.026390 -> 0.993572 (-3.20%). H2c -> H2d mean warm 7.799703 ->
7.777941 ms (-0.28%), median 2.553292 -> 2.633125 ms (+3.13%),
p95 22.380500 -> 21.540709 ms. Empty-cache mean 10.116635 ->
10.032009 ms. Same probe/path/MLM workload (570 masked rows,
93 batches). Peak host RSS 1362329600 -> 1266417664 bytes;
MPS snapshots unchanged. Retain H2d for removal of unused work,
not a demonstrated material speedup. One process per variant;
raw reports and test count not independently checked.
