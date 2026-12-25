# Ukrainian text normalization for NeMo

This project converts written Ukrainian into spoken text for a text-to-speech system. It supplies Ukrainian grammars for [NVIDIA NeMo Text Processing](https://github.com/NVIDIA/NeMo-text-processing) and a separate runtime for choosing readings in context. Its output is text. Speech synthesis happens downstream.

For example, the optional identifier grammar reads `QF-007` as **к’ю еф дефіс нуль нуль сім**. Keeping both leading zeros matters for a code. A quantity in a sentence raises a different question. Should `2` be read as *два*, *дві* or another inflected form?

## Choose a method

| Research question | Entry point | How the reading is chosen |
|---|---|---|
| What can the grammar generate? | [Sentence API](uk/sentence_candidates.py) | Weighted finite-state transducers (WFSTs) classify the sentence and generate ranked readings. |
| What does a deterministic baseline produce? | `uk-tn --mode deterministic_routed` | A fixed classification routes spans to class-specific grammars. |
| Can local context resolve ambiguity? | `uk-tn --mode rules` (CLI default) | A rule selector examines alternatives and can leave the input unchanged. |
| What do learned scores and morphology add? | `hybrid_pll` or `hybrid_spacy_pll` | A semantic classifier and masked language model help select candidates. The latter mode defaults to hard morphological filtering. |

Read the [architecture walkthrough](docs/architecture.md) for the algorithms and a worked ambiguity example. The [evaluation guide](docs/evaluation.md) explains how to compare them.

## Try the native grammar

Run `./setup.sh` from the repository root, then `source .venv/bin/activate`. See [installation and migration](docs/setup.md) for prerequisites and older checkouts. NeMo uses a relative link to [uk/](uk/), so editing that directory updates the source for the next Python process.

For both hybrid modes, run `./setup.sh --hybrid`. See [model installation and offline checks](docs/setup.md#optional-hybrid-inference).

With the virtual environment active, run

```sh
python - <<'PY'
from nemo_text_processing.text_normalization.uk.sentence_candidates import normalize_sentence

print(normalize_sentence(
    "Код заявки QF-007 підтверджено.",
    profile="strict",
    wfst_extensions=True,
    identifier_extensions=True,
    cache_dir=".cache/demo",
))
PY
```

Expected output is **Код заявки к’ю еф дефіс нуль нуль сім підтверджено.** The first run compiles graphs and may take several minutes. Later calls can reuse the same cache.

To inspect candidate generation and compare it with contextual rules, run

```sh
python scripts/sentence_candidates.py 'Я маю 2 книжки.' --profile strict --show-tags --max-candidates 3 --cache-dir .cache/demo
uk-tn --mode rules --cache-dir .cache/demo 'Я маю 2 книжки.'
```

The commands use different selection methods. The CLI does not expose the native expression and identifier flags. Use the Python example above for those grammars.

## Where to work

| Location | Role |
|---|---|
| [uk/](uk/) | Ukrainian grammar source, lexical tables, reading policies and candidate analysis |
| [runtime/](runtime/) | Installable Python package and command-line interface |
| [scripts/](scripts/README.md) | Commands for inspection, regression, evaluation and historical experiments |
| [tests/](tests/) | Grammar, runtime, integration and research protocol checks |
| [data/](data/) | Local development fixtures. The newer spelling dataset is supplied separately. |
| [archive/](archive/README.md) | Earlier architecture, English LM and optimization experiments with separate tests |
| [docs/](docs/README.md) | Current guides, evaluation protocols and indexed research history |

The [pre-refactoring baseline](docs/evaluation.md#regression-baseline) covers 2,195 tests at `9c67635`. The earlier [v1.1.0 release](docs/RELEASE-v1.1.0.md) describes a different revision. For a complete regression run use fresh output and cache directories.

```sh
python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression --output-dir outputs/regression
```

This independently authored extension uses NeMo's graph infrastructure and Pynini. Retain the upstream Apache 2.0 license and notices when redistributing upstream code.
