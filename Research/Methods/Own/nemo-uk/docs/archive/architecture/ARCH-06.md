# ARCH-06A — Configurable selection policies

Parent 82a132a verified in Archive421.zip: 6/6 tests, 1.148 s;
208/208 outputs and 156/156 contextual decisions match d20f3e0.
Isolated import passed. Shared weights and saved v2 head enabled.
Head load 0.00536 s; semantic provider setup 0.00232 s after
MLM setup (5.14013 s). Parser load 1.39424 s. Seven provenance
misses, 22 hits, zero failures, 21 graphs, 74055 states,
1.17309 s build including 0.02597 s rewrite. Separate measured
setup costs, not new latency or independent accuracy claims.

## Configuration

Only installed package changes; historical experiment scripts frozen.
Existing mode presets unchanged: rules, deterministic_routed,
hybrid_pll (none), hybrid_spacy_pll (hard). Optional explicit
morphology_policy override on hybrid presets: none, hard, soft.
Hard = existing compatible-only filtering, singleton bypass,
empty abstention. Soft retains every candidate and ranks using
full-context PLL minus a finite fixed penalty for incompatible forms,
only when exact provenance exists and at least one compatible form
exists. Unknown/missing provenance gives no penalty. No separate
confidence estimate. No changes to semantic groups, boundaries,
candidate generation or fallback rules. Soft is opt-in and requires
explicit positive penalty. Ranking margin uses adjusted score.
Trace retains raw PLL, rank score and applied penalties.

Expose existing semantic/PLL margins and selector budgets in CLI;
max_candidates 1..32 is selector budget, analysis cap stays 32;
max_scored_spans 0..64, zero disables multi-candidate scoring.
Default 32 and 16 unchanged. No new dependencies. No changes
to pinned models, training data or grammar fingerprint.

## Verify

    python scripts/run_tests.py --target tests/test_runtime_policies.py --target tests/test_packaged_runtime.py --output-dir outputs/arch06 --cache-dir .cache/regression
    python scripts/verify_packaged_runtime.py --cache-dir .cache/regression --semantic-head .cache/semantic-head-v2.json --reference outputs/hybrid-performance.json --output outputs/runtime-parity-arch06.json
    python scripts/evaluate_morphology_policies.py --cache-dir .cache/regression

19 targeted tests (13 policy + 6 package). Existing 208 output
parity gate required. Five fixed diagnostics none, hard, soft
penalty 1/2/4 on 52 previously inspected DEV records. Shared
sentence cache across modes; logical workload only. No policy
selection based on this small fixture; soft penalties are not
calibrated. Do not change default until reviewed fresh DEV supports
a policy. Next: ARCH-06B review policy errors and add reviewed
contextual morphology evaluation; ARCH-07 multi-span; independent
TEST before comparative scientific claims. Local runtime validation
pending.
