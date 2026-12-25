# OPT-01 — Observational hybrid computational profiling

Status: instrumentation implemented; local measurement pending.
Baseline: frozen v1.0.0 source commit, H1 hybrid_hard_lex settings.
Use existing 185 no-caller-lock calibration inputs and saved H1 outputs.
No gold spans or references read. No model training or policy change.
No runtime/grammar source edits; temporary call-site wrappers in
a dedicated profiling process, restored on exit. Runtime identity
must match prior quality run except documentation revision.

## Measurements

- WFST N-best analysis, classification paths, token lattices and probes.
- Rule/hybrid/numeric selection, candidate groups, deterministic evidence,
  morphology features/filtering, protection and reconstruction.
- Semantic provider, encoder, parser, MLM provider and scorer.
- Numeric proposals, temporal/quantity realization, composition, lexical.
- Inclusive and exclusive nested host wall time and calls/errors.
  Exclusive sums avoid double-counting, residual includes uninstrumented
  work, timing overhead and final synchronization.
- Raw/final paths, alternative and candidate occurrence counts, limit hits,
  selected group counts, trace decisions and semantic source distribution.
- Actual semantic/parser/PLL provider calls and MLM completed masked
  rows/forward batches vs logical trace masked rows; routing strata.
- Provenance hit/miss/failure/build deltas, feature-graph stats.
- First full pass (lazy preparation), two profiled warm passes by
  default, uninstrumented warm control using same analysis capture.
- Provider load metadata, host peak RSS, MPS current/driver allocation
  at pass boundaries or CUDA allocator peaks. Not isolated GPU peaks.

All calls must match the frozen H1 output string. Strict input and
runtime hash checks. Store per-record IDs and workload/timing data,
no raw text in profile report. Use the same cache/head/device arguments
as M06C; no cache purge or new training. Local report is immutable,
numbered under the existing DEV output directory.

    python tests/test_core_hybrid_profile.py
    python scripts/profile_core_hybrid.py --cache-dir .cache/strict

Expected 6 synthetic tests; 185 first-pass rows, 370 profiled warm rows,
185 control rows. Report stdout aggregate only; retain full JSON locally.
No local tests or model execution performed by repository editor.

## Interpretation rules

Stage attribution is host wall time, not kernel profiling; synchronize
only request boundaries to avoid altering intermediate execution.
Async accelerator operations may be charged to later work. Do not
add inclusive stage times. Wrapper overhead and warm cache order
limit absolute comparison; control is descriptive. Candidate
occurrences are not distinct normalized forms. Semantic source and
reason counts are traces, not correctness labels. Routing strata
count actual provider invocations, parser-only separated from encoder
and PLL; no-provider does not mean no other processing.

OPT-01 is complete only after user-reported measurements and
bottleneck analysis. Rank OPT-02..10 by measured cost and workload,
not by speculative changes. Preserve v1.0.0; optimized H2 separately.

## Researcher-reported OPT-01 results

Source: local opt01-profile-01.json aggregate stdout, H1 MPS.
185 CAL records, two profiled warm passes (370 calls), 185
uninstrumented control calls. Output equality reported for all.
Profiled total 4.363841706 s, median 3.983062 ms, p95 44.57775 ms,
mean 11.794167 ms, 84.787677 service records/s. Control median
3.903250 ms, p95 44.571875 ms, mean 12.265299 ms. Do not infer
instrumentation speedup; cache order and run variation confound.
Raw local report and six-test count not independently inspected.

| Exclusive stage/group | Warm ms | Approx share |
|---|---:|---:|
| MLM score | 1209.876 | 27.72% |
| WFST span probe | 1193.635 | 27.35% |
| Encoder | 790.376 | 18.11% |
| WFST classification paths | 512.291 | 11.74% |
| spaCy parse | 251.569 | 5.76% |
| WFST token lattice | 176.152 | 4.04% |
| WFST analysis remainder | 109.226 | 2.50% |
| All other work and unattributed | 120.717 | 2.77% |

WFST total 1991.304 ms (45.63%); encoder+MLM 2000.252 ms
(45.84%). These are nested exclusive host-wall-time buckets,
not kernel timings. Unattributed 18.038 ms included in other.

| Routing stratum | Calls /370 | Total seconds | Mean ms |
|---|---:|---:|---:|
| No provider | 214 | 1.201519 | 5.615 |
| Parser only | 112 | 0.524866 | 4.686 |
| Encoder without PLL | 38 | 1.364613 | 35.911 |
| PLL | 6 | 1.272843 | 212.141 |

Counts are executions, not independent sentences. 44/370 use
encoder and/or PLL; six PLL executions account for 29.17% of
wall time. 40 semantic/encoder calls, 140 parser calls, 40 PLL
calls, 62 actual MLM forward batches, 380 actual masked rows
(equal logical count), zero provider-error spans. 170 singleton
selections; 690 original and 210 retained group candidate
occurrences (not a pure pruning-rate measure due to early exits).
456 probe attempts, 518 token lattices, 10 path-limit events,
zero probe-limit events. Do not reduce N-best limits without
candidate/decision equivalence evidence.

Warm provenance 114 hits, zero misses/failures/build time.
Across all passes 200 hits, 28 misses, 28 entries, zero failures;
21 feature graphs, 74055 states, compilation 1.514941 s,
rewrite 0.081719 s. Repeated-input warm hits do not establish
production cache effectiveness.

Memory after first and every subsequent pass: MPS current
440804096 bytes, driver 1093271552 bytes, host peak RSS
1087176704 bytes. These quantities overlap; do not sum.
MPS snapshots are not peaks. Setup RSS 271712256 bytes.
MLM load 5.143189 s, parser 1.509796 s, semantic prep
5.144474 s (includes shared MLM load), head 0.006157 s.
Do not sum overlapping preparation times.

## Source-level optimization priorities (proposed)

OPT-04A first: masked-position-only XLM-R vocabulary projection.
LocalMLM.score currently computes model(**inputs).logits over all
sequence positions, then selects logits[rows,cols,:]. For the
verified supported XLM-R MLM architecture, investigate backbone
hidden states followed by lm_head only at masked positions.
Retain all masked rows, full vocabulary, full PLL, batching,
tokenization, candidate budgets and existing model weights.
The vocabulary-logit tensor changes from B x L x V to B x V;
actual memory/latency benefit and numerical equivalence unmeasured.
Validate model class and head semantics; compare per-candidate
scores, rank, tie/abstention, decisions and output. No silent
change to scoring objective. Use fresh-process benchmark and
allocator snapshots; require no output/decision regressions on DEV.

OPT-03A next: WFST probe reuse. probe_span uses surface slice,
requested ordered classes, profile, locale, candidate limit and
grammar context; investigate bounded surface-local immutable
candidate cache with correct offset reattachment. Preserve every
candidate/weight/order, negative results, and error semantics.
Measure unique vs repeated surface workloads and memory overhead.
Do not cache final contextual selections by surface alone.

OPT-03B: inspect duplicate primary classification in
_path_candidates (lattice extraction and classify_sentence).
Reuse only if exact primary tie handling and path inventory
can be preserved. No premature max_paths reduction.

OPT-05A: encoder returns sentence_mean and span_mean with
separate device-to-host conversions; semantic provider uses only
sentence_mean. Investigate dedicated equivalent sentence-only
feature path. Span markers make per-span encoder input different;
cannot assume one unmarked encoding is equivalent.

OPT-02: refine routing after above equivalence-preserving
experiments. 88.11% of calls already avoid encoder/PLL; do
not force singleton or bypass context based on calibration results.
OPT-06: defer larger provenance cache; measure novel surfaces.
OPT-07/08/09: budget changes, quantization, distillation only
as separately versioned quality-cost experiments. OPT-10:
compare H2 variants and H1 on same inputs/configurations.

OPT-01 measurement/analysis completed. No optimization implemented
in this commit; proposed order differs from original numbering
because measured cost favors projection and WFST reuse. Preserve
frozen H1 and TEST custody. No independent or production claims.
