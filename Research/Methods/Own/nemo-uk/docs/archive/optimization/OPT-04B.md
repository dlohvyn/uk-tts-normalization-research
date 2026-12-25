# OPT-04B — Equal-length cross-candidate packing

H2e = H2d + within-span candidate PLL row packing. All preceding
optimizations enabled in both arms. Separate experimental selector
copies frozen choose, inserts prefill after all guards and budgets
and records logical scores in original order; same ranking and
abstention logic. Baseline uses the same wrapper with prefill disabled.
Frozen runtime/grammar untouched.

Tokenize each uncached candidate independently with existing validation;
bucket rows by identical tensor shape, dtype and keys, no padding.
Pack within original max batch size; preserve individual masked
positions and scatter each log probability to original candidate/token
order. Only pack when fewer batches than sequential scoring. Empty,
singleton, budget-exhausted and cached choices retain original path.
On ValueError/RuntimeError fall back to original sequential scorer,
publish no partial candidate scores. Fallbacks count as failed DEV
qualification for performance; partial physical work may exist.
No context/selection cache changes, vocabulary restriction, new model
or reduced PLL objective.

    python archive/tests/test_opt04b.py
    python archive/scripts/compare_opt04b.py --cache-dir .cache/strict --repeats 3

Five tests: tiny random XLM-R positive-gain numerical comparison,
no-gain path, shape isolation, fallback publication, cache/disable.
No downloads. Two fresh processes, 185 CAL records, three warm
and initially-empty probe-cache passes each. Exact initial/final
analysis, decisions, ranks, semantic scores and H1 outputs; compare
logical PLL/mean/span scores with absolute tolerance 0.001 and token
counts exact. Same physical masked rows; forward batch reduction
must agree with source-level packing accounting. No fallback in
measured warm track. Report equivalent with no batch gain if no
compatible groups reduce work; do not claim optimization in that case.
Positive batch gain not sufficient for production speedup. MPS memory
snapshots not peak allocation; narrow repeated CAL and single process
per arm. No TEST or reference annotations read. Local execution pending.

## Researcher-reported result

OPT04B_DEV_EQUIVALENT. 185 CAL outputs, exact analysis/decision/rank
and semantic score digests; 20 score pairs, max PLL error 9.62615e-6,
mean PLL 8.75105e-7, span mean PLL 0. No errors or fallback.
555 warm calls each; physical masked rows 570 unchanged.
Forward batches 93 -> 81 (-12.90%); nine considered groups,
six packed (60 -> 48 batches), three no gain. Mean warm
7.736795 -> 7.672868 ms (-0.83%); median 2.646000 -> 2.668333,
p95 22.699333 -> 22.832291. Empty-cache mean 10.065476 ->
9.830099 ms. Peak host RSS 1237712896 -> 1355333632 bytes
(+9.50%); MPS snapshots unchanged. Retain H2e as optional
DEV-equivalent candidate; batch reduction established, end-to-end
speed benefit not robustly established. Raw artifacts and test count
not independently checked.
