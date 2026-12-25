# How a written sentence becomes spoken Ukrainian

[Project overview](../README.md) · [Evaluation](evaluation.md)

The system separates two questions. **Generation** asks which spoken forms the grammar permits. **Selection** asks which form fits this occurrence. Ukrainian agreement makes the distinction visible even for one digit.

## Trace a sentence

At revision `9c67635`, the [README demonstration](../README.md#try-the-native-grammar) produced the following observations for *Я маю 2 книжки.*

| Stage | Observation |
|---|---|
| Classification | The digit becomes `cardinal { integer: "2" }`. The surrounding words remain text. |
| Native candidate generation | The three returned forms were *два* (cost 0), *двом* (1) and *дві* (1). |
| Native minimum cost | *Я маю два книжки.* The noun requires feminine agreement, so this reading is incorrect. |
| Separate runtime, rules mode | *Я маю 2 книжки.* The digit remained unresolved. |
| Desired reading | *Я маю дві книжки.* The grammar supplied the correct candidate. Ranking or contextual resolution still has to select it. |

Weights express path costs. They are not calibrated probabilities. Tied alternatives at the candidate limit may vary. This example illustrates one error type and makes no claim about hybrid performance.

## Native sentence path

1. The [classifier](../uk/taggers/tokenize_and_classify.py) combines class grammars for numbers, dates, quantities, lexical forms and other tokens. The sentence API takes the best tagging and applies date routing where appropriate.
2. The [verbalizer](../uk/verbalizers/verbalize_final.py) composes the tags with spoken forms. Ukrainian [tables](../uk/data/) supply lexical and inflectional information.
3. [Candidate extraction](../uk/sentence_candidates.py) obtains distinct low-cost sentence readings. `normalize_sentence` returns the first. Use `generate_sentence_candidates` for alternatives.

Pass the reading profile explicitly. Normalization defaults to `strict`, while the lower-level classification and generation functions default to `legacy`. [Reading policies](../uk/reading_policy.py) also permit selected simplifications or scale expansions through `simplify` and `expand`. An input locale directs interpretation of formats such as dates. The output language remains Ukrainian.

The [expression grammars](WFST-P2-1-P2-2.md) require `wfst_extensions=True`. The [identifier grammar](WFST-P2-3.md) additionally requires `identifier_extensions=True`. Neither is enabled by default.

## Packaged normalization pipeline

[HybridRuntime.normalize](../runtime/src/uk_tn_runtime/runtime.py) processes one sentence at a time. The configured mode determines whether the runtime follows a fixed classification or considers alternatives in context.

```mermaid
flowchart TD
    A[Written Ukrainian text] --> B[Validate input and resolve locale]
    B --> C{Mode}
    C -->|deterministic_routed| D[Route fixed classes to their grammars]
    D --> Z[Spoken text]
    C -->|rules or hybrid| E[Generate hypotheses aligned to the source]
    E --> F{Selection method}
    F -->|rules| G[Rule selector]
    F -->|hybrid| H[Optional numeric and temporal proposals]
    H --> I[Hybrid selector]
    G --> J[Apply span decisions and reconstruct text]
    I --> J
    J --> K[Refine linguistic forms in order]
    K --> L[Verify protected intervals]
    L --> Z
```

Source protection constrains both contextual selectors before they can edit a locked span. The final verification checks that later refinements respected the same constraints. The deterministic route rejects explicit locks because it does not provide the required edit history.

### Follow one sentence through the code

| Stage | Code | Output |
|---|---|---|
| Prepare input | `_prepare` and [protection](../runtime/src/uk_tn_runtime/protection.py) | Validated caller locks, optional structurally protected regions and the input format locale |
| Generate candidates | [Hypothesis analysis](../uk/hypothesis_analysis.py) | Classification paths and candidate readings aligned to character intervals in the original text |
| Select and reconstruct | `_analyze_and_select`, [rules](../uk/contextual_selection.py), [hybrid scoring](../runtime/src/uk_tn_runtime/selector.py) and [reconstruction](../uk/reconstruction.py) | Choices or abstentions for each span and the resulting sentence |
| Refine | `_realize` | An updated analysis and reconstructed text after each enabled pass |
| Verify and return | `normalize` and `RuntimeResult` | Final text, decisions, protected intervals and per-pass diagnostics |

The raw analysis uses a fixed candidate limit of 32. The runtime setting `max_candidates` separately limits contextual scoring and refinement. This separation allows experiments to vary the selection budget while keeping the initial search unchanged.

Hybrid selection can use semantic scores, morphological compatibility and masked language model pseudo-log-likelihood (PLL). Numeric context can propose additional choices, followed by temporal and digit context. The selector uses the resulting alternatives directly. An abstention preserves the source interval at that stage.

### Why stage order matters

Each enabled pass sees the preceding pass's updated analysis and text. In order, the runtime applies temporal realization, quantity inflection, compound composition, compound quantities, measurement readings, mathematical expressions and lexical refinement. For example, applying measurement handling before mathematics gives it the first opportunity to interpret a dimension such as `10×20 см`.

The hybrid [measurement](P2-1-EXTENSION-MEASURE.md) and [math](P2-2-EXTENSION-MATH.md) passes operate after selection. Their native counterparts operate inside the graphs. Record the implementation family even when both experiments share a milestone number.

### Demonstrate a protected interval

```sh
uk-tn --mode rules --cache-dir .cache/demo --protect 4:7 --json 'Код 007.'
```

The half-open character interval `[4, 7)` covers `007`, excluding the period. The result retains *Код 007.* The digit span has status `abstained` and reason `protected_source_interval`. This distinguishes deliberate preservation from failure to recognize a digit sequence.

For debugging, pass `include_analysis=True` to the contextual Python API. The `analysis` field contains final hypotheses. If a pass that can change them is enabled, `initial_analysis` also contains the original hypotheses. Compare the two with `decisions`, `trace` and the per-pass diagnostics to locate the source of a change.

### Runtime lifetime

[RuntimeConfig](../runtime/src/uk_tn_runtime/config.py) validates combinations of modes, passes and budgets. [Providers](../runtime/src/uk_tn_runtime/providers.py) validate the saved head when configured and load neural models lazily. A runtime reuses model resources and bounded caches across calls. Each hybrid sentence gets a fresh selector, scoring budget, parse cache and trace. Use one runtime per sequential worker.

Execution profiles `h1`, `h2d` and `h2e` control optimization. They do not enable linguistic options. The CLI defaults to `rules` and `h1`. The optimized profiles require hybrid modes. See the [release evidence](RELEASE-v1.1.0.md) for the scope of equivalence testing.
