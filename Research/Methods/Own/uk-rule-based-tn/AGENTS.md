# Agent instructions — Rule-Based TN

Scope: this module only. Baseline: v0.6.0 research release. Read `README.md`; open `specs/IMPLEMENTATION.md` for code changes, `specs/QUALITY-GATES.md` for tests or metrics. Read only relevant class specs from the repository's approved TN Methodological Baseline v1.0. If absent, report the gap; do not invent policy.

- Work on the requested issue only. Do not redesign the pipeline or import old TN engine rules without approval.
- Use `core_normalizer()` for Standard Core; preserve the historical `Normalizer()` profile.
- Prefer shared parsing, realization, grammar and declarative resources over per-example regex patches. Preserve input coordinates, semantic value, precision, sign, structure and unaffected text.
- Never silently change class definitions, reading policy, rule priority, span boundaries, resources or references. Document intentional changes; request approval for methodological changes.
- Do not tune against independent TEST. Never derive gold from the engine under test. Report unresolved spans separately from missed entities.
- Before edits, run targeted tests; after edits, run targeted and full tests, compare affected and competing classes, and replay the frozen engineering set when available. Keep test expectations intact unless independently justified.
- Report changed files, observed metrics and denominators, regressions, intentional differences, limitations and unavailable checks. Never claim a check was run if it was not.
- No runtime network calls, model dependency, or unbounded cross-request document cache. Use Python and keep resources portable.

Default verification: `python -m unittest discover -s tests -q`. Baseline expects 389 methods, 3 historical expected failures. Do not suppress failures or update snapshots merely to pass.
