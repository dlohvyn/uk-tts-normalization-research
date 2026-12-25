# Quality gates and monitoring

## Baseline and workflow

v0.6.0 is an integrated research release, not a qualified method. Freeze the current code/config/resources and independently validate references before DEV or TEST claims. The original suite has 389 tests: 386 pass, 3 historical expected failures in `tests/test_prototype.py` (legacy genitive, digit context, unknown spaced unit). Do not treat expected failures as passing cases or fix legacy behavior accidentally.

For every patch:
1. Record task ID, affected classes, input locales, expected policy/behavior, baseline commit and corpus revision. Run targeted tests before editing.
2. Add positive, contrastive, malformed/ambiguous and multi-span tests as applicable. Test all affected locales and exact original offsets, class, replacement, attributes and unaffected text.
3. Run `python -m unittest discover -s tests -q`; no new unexpected failures. Verify default Core and relevant legacy behavior. For a performance-only patch compare full reports, including candidate decisions, with the frozen baseline; require exact equivalence on replay.
4. Evaluate unchanged reference data under identical configuration before/after. Review every lost success and unexpected rewrite. No silent changes to datasets, target alternatives, priority or punctuation policy. A deliberate behavior change requires evidence and a documented delta.
5. Record measured metrics and limitations. Do not invent numerical acceptance thresholds for independent accuracy or latency; agree them before qualification.

## Commands

From module root (runtime + agent kit overlaid):

```sh
python -m unittest discover -s tests -q
python -m unittest discover -s tests -p 'test_core_numeric.py' -v
python experiments/evaluate_schema.py /path/to/records.jsonl --output /tmp/tn-metrics.json --details /tmp/tn-details.jsonl --locale uk-UA
```

Optional flags: `--semantic /path/to/semantic_annotations.json`, `--punctuation-policy legacy`. For text-only neural predictions: `--predictions /path/to/predictions.jsonl` (exactly one `{id,text}` per record). Dataset files are intentionally not bundled. Use the approved dataset schema and validated references; supplied validator covers an executable subset, not linguistic certification.

Minimal schema example (illustrative, not validated gold):

```json
{"id":"example-001","text":"Маса 5 кг.","source":{"input_locale":"uk-UA"},"spans":[{"start":5,"end":9,"class":"MEASURE","locale":"uk-UA","targets":[{"text":"п’ять кілограмів"}]}]}
```

The engine receives only source text and externally configured record locale, never gold spans or per-span gold locales. Sidecar semantic annotations map record ID -> string span index -> expected attribute fields. Alternative targets must be independent across spans; dependent alternatives are unsupported. For no-target preservation probes, use `spans: []` only if explicitly intended. Missed entities must not become negative examples.

## Metrics contract

Report counts and rates, by class and micro-average where relevant. Undefined denominators = null, not 100%.

- Boundary P/R/F1: exact resolved offsets; joint P/R/F1: exact offsets plus class. These measure realized spans, not all detected candidates.
- Classification accuracy given correct boundary: joint TP / boundary TP.
- Conditional verbalization: accepted replacement / joint TP. Semantic accuracy: correct annotated fields / matched annotated spans; report annotated coverage.
- Span E2E: correct boundary, class, accepted reading and checked semantics / all target spans. Strict uses preferred target; compatible uses explicit alternatives.
- Full text exact/compatible: reconstructed reference including untouched context and punctuation. Joint success also requires all expected spans correct and no extra resolved spans. Text-only methods have text metrics only.
- Preservation: joint success on designated no-target rows. Unresolved input rate: inputs with any unresolved trace. Distinguish `undetected`, `unresolved_overlap`, `wrong_class_or_boundary`, `verbalization_error`, `semantic_error`, and false positives.

Do not compare results across different reference revisions or punctuation policies without explicitly labelling them. Engineering probes are not independent TEST. Historical punctuation targets conflict with the current policy; keep them frozen and adjudicate separately. Core DEV/TEST remain unqualified.

## Performance monitoring

Use identical Python/platform, profile, locale, text, resource snapshot and warm-up. Compare median of >=3 measured calls (exclude initialization and serialization; report both separately if needed), chars/sec, candidate/trace counts, and output/report equivalence. Exercise short and long mixed, calendar, lexical, plain and unresolved text; record timeouts separately, not zero. Do not infer asymptotic complexity or production throughput from synthetic repeats. Measure memory separately if required. Keep corpus and outputs outside runtime.

## Agent handoff record (one short entry per task)

```
Task / baseline commit / config:
Changed files and reason:
Tests: commands; passed/failed/expected; not run:
Dataset: revision; rows/spans; locale/policy; reference status:
Metrics: before -> after; denominators; lost successes; FP/FN:
Performance: environment; workloads; latency; report equality (if relevant):
Intentional changes / remaining issues / next action:
```
