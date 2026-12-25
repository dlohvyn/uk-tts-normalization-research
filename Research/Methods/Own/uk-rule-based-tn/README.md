# Rule-Based TN — v0.6.0

Independent deterministic Ukrainian text normalization research prototype for TTS input. Python 3.13.5 tested; standard-library runtime. All 13 Standard Core classes are represented by 41 rules; format coverage is partial. This is not an independently qualified baseline.

## Use

Place `rule_based/` on the Python import path. Keep all JSON files under `rule_based/resources/` with the package. No training, model downloads, or external service required for the default Core profile.

```python
from rule_based import core_normalizer

n = core_normalizer("uk-UA")
result = n.normalize("Ціна 150,25 грн; маса 5 кг.")
print(result.text)
print(result.trace)
report = n.inspect_candidates("USB та HDMI.")
print(report.decisions)
```

`normalize(text)` returns `Result(text, trace)`. `inspect_candidates(text)` returns `CandidateReport(result, decisions)`. Offsets are zero-based, half-open Python Unicode code-point indices into the unchanged input. Resolved traces replace their spans; unresolved traces preserve their source. Unrecognized text may have no trace.

## Configuration

```python
n = core_normalizer(
    locale="uk-UA",
    punctuation_policy="preserve_terminal",
    latin_names="en-GB",
    symbol_mode="READ_SYMBOL",
)
```

Input locales: `uk-UA`, `en-GB`, `en-US`; output language: Ukrainian. Input locale controls notation, not translation. Optional arguments: `units_path`, `lexical_directory` (three JSON dictionaries), `initialism_mode`, `symbols_path`. Use `punctuation_policy="legacy"` only to reproduce older dot handling. The default `Normalizer()` is a separate historical scanner-first profile, not the integrated Core engine.

## Layout

- `core.py`, `engine.py`: profile and orchestration.
- `registry.py`, `rule_contracts.py`, `rules/`: rule registration and class-local decisions.
- `patterns.py`, `parsing/`, `context/`: recognition, semantic parsing and context constraints.
- `execution/`: candidate generation, eligibility, selection, reconstruction and legacy experiments.
- `verbalization/`, `resources/`: shared realization functions and lexical/morphological data.
- `punctuation.py`, `results.py`: dot policy and source-coordinate result contract.

Keep the source immutable during each call. Do not interpret a missing trace as proof that the input is fully normalized. Contextual morphology, ambiguous entities, punctuation segmentation, unsupported formats, and document-scale performance remain research limitations.

## Development

The separate v0.6.0 agent kit contains scoped `AGENTS.md`, implementation and monitoring specs, original unit tests, and the schema-v1 evaluator. Overlay it at this directory only if needed. Research datasets, historical reports and benchmark outputs are intentionally excluded from this runtime archive.
