# OPT-03A — Surface-local WFST probe reuse

H2a qualified on DEV (OPT-04A); use it as common provider for both
variants. H2b = H2a + bounded 128-entry LRU at the existing
hypothesis_analysis.probe_span call site, scoped to one runtime
experiment. No runtime or grammar file changes. Baseline H2a wraps
same call site with capacity zero to account for probe calls.

Verified frozen probe uses surface slice only (no surrounding text);
key exact surface, ordered requested kinds, profile, graph cache
directory, format locale, candidate budget. Per-process runtime/
grammar identity frozen. Cache immutable hypotheses/candidates with
relative offsets; reattach exact absolute code-point offsets.
Preserve ordering, costs, interpretation and empty successful tuple.
Never cache exceptions. Do not cache contextual selection or neural
scores. No normalization of surface, no budget changes. Entry limit
not a byte cap; no cross-process persistence.

## Local execution

    python archive/tests/test_opt03a.py
    python archive/scripts/compare_opt03a.py --cache-dir .cache/strict --repeats 3

Six pure synthetic tests. Two fresh processes, same model, H2a provider,
device, inputs, graph and semantic head identity. Initial validation
and repeated validation after measurement compare full initial and final
analysis digests (including paths, candidates, weights and limits),
decision/rank and output. Every execution must match frozen H1 output.
Warm track starts with populated cache from validation. Empty-surface-
cache track clears only probe cache at each pass start; no new corpus,
no disk/model cold start. Three passes each, 555 requests per track.
Same seeded permutations for both variants. Report hit/miss/eviction,
underlying probe seconds, memory snapshots, end-to-end latency and
neural workload. Require equal attempt count and neural workload,
zero mismatches/errors, at least one hit. Preserve exact results,
not claim speedup until measured. --reverse repeats process order.
Output reports numbered, aggregate stdout. No TEST access.

Limitations: repeated CAL surfaces, no novel surface production
estimate; process order and host timing variation. No pure kernel
measurement. Future unique-surface and longer-input qualification
before integrating. Local execution pending.

## Researcher-reported results

OPT03A_DEV_EQUIVALENT. MPS, 185 CAL, three warm and three
initially-empty-cache passes (555 each per variant). All full
initial/final analysis, decision, output digests matched. 570
masked rows and 93 forward batches in each warm track.
Warm H2a -> H2b mean 11.654660 -> 8.966294 ms (-23.07%);
median 3.932584 -> 3.347166 ms; p95 44.333917 -> 25.399417 ms;
service records/s 85.8026 -> 111.5288. Probe seconds
1.802602 -> 0.256810 (-85.75%), 616/684 hits (90.06%),
68 misses/evictions, zero failures. Initially-empty mean
11.761452 -> 10.863363 ms (-7.64%), 96 hits /228 per pass.
Peak RSS 1253113856 -> 1238138880 bytes (single trial);
MPS snapshots unchanged. No production memory saving claim.
Retain H2b as DEV-qualified; raw reports and test count not
independently checked. Novel surface workload remains open.
