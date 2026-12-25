# P2.3 identifiers in the Ukrainian WFST pipeline

P2.3 adds an opt-in `identifier` token to the existing classifier and
verbalizer. P2.1/P2.2 remain available through `wfst_extensions=True`.
Enable `identifier_extensions=True` as well to add P2.3. The default
normalizer and the P2.2-only path retain their previous behavior.

```python
from nemo_text_processing.text_normalization.uk.sentence_candidates import normalize_sentence

normalize_sentence(
    "Код заявки QF-007 підтверджено.",
    profile="strict", wfst_extensions=True, identifier_extensions=True,
)
# Код заявки к’ю еф дефіс нуль нуль сім підтверджено.
```

The NeMo `ClassifyFst` and `VerbalizeFinalFst` constructors also accept both
flags. Set them on both components. The upstream `Normalizer` does not forward
these flags. See the component setup in [the P2.1/P2.2 guide](WFST-P2-1-P2-2.md).
The direct component constructors use the legacy profile, while the sentence
API accepts all four reading profiles.

## Rules

- `uk/taggers/identifier.py` composes the existing alphabet registry, digit
  and cardinal WFSTs. It handles uppercase letter codes, hyphenated codes,
  attached numeric suffixes, model suffixes, standard numbers and versions
  prefixed by `v`. Compact letter-number forms and short model numbers
  need a code or model cue. Leading
  zeros and written separators are retained in the spoken reading.
- `uk/wfst_extensions.py` connects the token to both sentence graphs and
  adds bounded context for bare numeric codes, short model numbers and
  unprefixed dotted versions. Code and model contexts preserve the P2.2
  protection for math and measurement. Literal-copy, password and phone
  requests remain on the existing path. Bare numbers after `номер` stay on
  the existing path. Registered currency codes are excluded from identifier
  prefixes. Bare spaced numbers require a standards designator or a context
  cue. Unprefixed dotted versions accept up to three components to avoid
  treating IPv4 addresses as versions.
- A spaced standard number defaults to digit-by-digit reading. A cardinal
  alternative is available for long numbers through the candidate API.
  A numbered model with a letter suffix can read its long numeric component
  as a cardinal. These conventions can be ambiguous without an explicit
  reading policy.
- Classification and verbalization use WFSTs. The extension performs no
  Python string replacement or model inference. FAR keys distinguish P2.3
  from P2.2 and the default path.

## Validation

With the Ukrainian extension installed into the NeMo checkout, run

```sh
python -m pytest -q tests/test_wfst_identifiers.py
HF_HUB_OFFLINE=1 python scripts/dev_evaluation.py identifiers \
  --dataset /path/to/uk-tn-spelling-dataset \
  --cache-dir .cache/tn-wfst-identifiers \
  --output-dir /path/to/new-results-directory
```

The evaluator compares P2.2 and P2.3 on all three DEV splits. Select
`--profile strict`, `legacy`, `simplify` or `expand` to evaluate each
reading profile. It writes input hashes, sentence and class metrics, changed
records and predictions. WER and CER use the first annotated target, and
accepted exact match also permits other annotated targets. The class
breakdown groups complete sentences containing that class.

The first compilation is resource intensive. DEV was used to design these
rules. Evaluate on independent TEST data before making a generalization claim.
