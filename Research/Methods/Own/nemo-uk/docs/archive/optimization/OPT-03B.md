# OPT-03B — Reuse classification lattice

H2c = H2b (masked-position projection + 128-entry probe cache)
plus single classifier composition per nonempty analysis request.
The frozen _path_candidates constructs a lattice, extracts N-best,
then calls classify_sentence, which composes the same escaped text
and classifier again for top_rewrite. The experiment retains
single-best extraction via rewrite.lattice_to_top_string on the
original lattice; never use lexically sorted results[0].text.
See Pynini rewrite API:
https://github.com/kylebgorman/pynini/blob/master/pynini/lib/rewrite.py
Local tiny graph tests verify API equivalence with the installed
version, including ties, cutoffs, weights, literal escaping,
empty input and rewrite failure. No grammar/runtime edits.
No changes to path budget, costs, ordering or candidate policies.

    python archive/tests/test_opt03b.py
    python archive/scripts/compare_opt03b.py --cache-dir .cache/strict --repeats 3

Six tests, two fresh processes with same H2a projection and H2b
probe cache enabled in both. Same 185 CAL inputs, warm and
initially-empty probe cache tracks (555 calls each per variant).
Exact initial/final analysis, decision and output digests; require
identical probe/cache and neural workload and path calls. Logical
classifier composition count derives from source path: 2 -> 1 per
nonempty invocation, not native kernel counters. Measure actual
path wall time and full request latency. Reuse validation from
OPT-03A. --reverse optionally reverses process order. No TEST.
Broader tie and locale coverage, fresh-process repeats and unique
surface tests required before production integration.
Local execution pending.

## Researcher-reported result

OPT03B_DEV_EQUIVALENT, 185 CAL, MPS. 555 warm calls each.
Classifier compositions 1110 -> 555 (source-derived count);
path stage seconds 0.757019539 -> 0.441599742 (-41.67%).
H2b -> H2c warm mean 8.409074 -> 7.835725 ms (-6.82%);
median 3.102291 -> 2.610875 ms; p95 22.274250 -> 21.865417 ms.
Service records/s 118.919 -> 127.621. Initially empty surface cache
mean 10.732772 -> 10.114728 ms. Identical cache attempts/hits/misses
and evictions, masked rows 570, forward batches 93. No analysis,
decision or output mismatches. Peak host RSS 1445429248 ->
1146388480 bytes; MPS snapshots unchanged. One process per variant;
RSS effect not independently attributable. Retain H2c as DEV
candidate. Raw artifacts and unit test count not independently
checked. Separate experiment timings not a cumulative speedup.
