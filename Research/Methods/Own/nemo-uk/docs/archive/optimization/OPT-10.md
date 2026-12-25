# OPT-10 — Controlled cumulative H1/H2 comparison

Compare frozen H1, H2d (projection + 128-entry probe cache +
single lattice + sentence-only pooling), and H2e (H2d + batching).
H2e optional because OPT-04B batch savings did not establish
material end-to-end speed gain. No additional routing policy.

    python archive/tests/test_opt10.py
    python archive/scripts/compare_opt10.py --cache-dir .cache/strict --blocks 3 --repeats 2

Three blocks, three fresh processes per block, cyclic order:
H1/H2d/H2e, H2d/H2e/H1, H2e/H1/H2d. Same pinned runtime,
head, device and CAL manifest. Preload model; initial validation
warms resources. Two 185-call warm passes and two initially-empty
probe cache passes per process; 370 samples per track/process.
Existing disk/graph/model cache remains warm. H1 original runtime
for timed calls, H2d without batch wrapper; H2e actual batching
selector. Validation uses identical score-observation wrapper.
Require every output match frozen H1, full analysis/semantic
fingerprints, ranks/decisions, logical scores within 0.001,
equal masked rows, forward savings matching batch accounting,
zero batch fallbacks. Repeat validation after timed passes.
Report per-process stats and median paired mean-latency reductions
across blocks, not a claim of statistical significance. Peak host
RSS and MPS snapshots separate. No TEST or reference annotations.
--blocks 1 for smoke only. Preserve numbered worker files.
Two synthetic aggregation tests, local execution pending.
Choose default after cumulative results; integrate in OPT-11,
freeze optimized research version in OPT-12. Broader surface,
length, locale and protection stress tests still required.

## Researcher-reported results

OPT10_DEV_EQUIVALENT, three cyclic process blocks, 185 CAL rows,
two repeats in each of two tracks per process; nine processes,
6660 timed calls. All 6 optimized-vs-H1 gates passed; 20 logical
score pairs per gate, max absolute PLL 0.000147656, mean PLL
0.0000144492, span mean PLL 0.0000362396, zero rank/output/
analysis/semantic mismatches or errors. 380 masked rows per
track/process; H1/H2d 62 forward batches, H2e 54; zero fallbacks.
Per-process medians across blocks:

| Variant | Warm mean ms | Warm median ms | Warm p95 ms | Records/s | Empty surface cache mean ms | Median peak host RSS bytes |
|---|---:|---:|---:|---:|---:|---:|
| H1 | 11.551529 | 3.838500 | 43.963750 | 86.568625 | 11.541932 | 1525579776 |
| H2d | 8.066498 | 2.669146 | 21.209625 | 123.969533 | 10.192108 | 1548238848 |
| H2e | 7.374467 | 2.644105 | 20.812750 | 135.603021 | 9.782691 | 1606287360 |

Paired mean warm reductions by block: H1->H2d
33.398/29.011/30.165%, H1->H2e 34.614/36.167/36.156%,
H2d->H2e 1.825/10.080/8.579%. Median paired reductions
30.16/36.16/8.58% warm; 11.69/15.19/3.96% empty-cache.
H2e consistently faster in all paired blocks; median host RSS
+5.29% vs H1 and +3.75% vs H2d. Keep H2e preferred optimized
profile, H2d no-batching alternative, H1 compatibility default.
No robust total memory reduction claim. Same linguistic output,
not quality gain. Repeated CAL, not independent TEST or deployment
throughput. Unit-test count and raw JSON artifacts not independently
verified. OPT-10 complete, integrate on separate branch.
