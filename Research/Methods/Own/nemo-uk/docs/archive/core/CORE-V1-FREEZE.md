# NeMo-UK v1.0.0 — Research snapshot

Frozen source commit: b52deed03c1212c6618ceddf617e1df1f62b2f49
Release branch: release/v1.0.0
Evaluation branch: research/nemo-core-m06-evaluation
Optimization branch: research/nemo-opt-01-profiling

Both new branches were created at the exact consolidated DEV commit.
The release branch is a named snapshot, not a protected immutable tag.
Connector does not expose tag creation. Create annotated v1.0.0
locally at the exact commit and push it; do not retarget the tag.
Do not advance the release branch during optimization.

Scope: Standard Core implementation, H1 hybrid_hard_lex, common
185 CAL comparison (5 methods), 10-config cumulative ablation,
warm performance diagnostic. See CORE-DEV-CONSOLIDATED.md at the
frozen commit. No independent TEST certification, N1 unavailable,
no production readiness assertion. Raw outputs, downloaded model,
semantic head and compiled graphs are local artifacts, not frozen
by a Git ref. Preserve them and their run metadata separately.
No package-version bump or merge to main in this research snapshot.
