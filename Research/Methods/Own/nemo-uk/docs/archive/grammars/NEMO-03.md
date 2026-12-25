# NEMO-03 — Cardinal morphology (phases A and B)

`cardinal_graph(case="nom", gender="m", animacy="inanimate")` returns a deterministic Pynini FST.
Input: existing canonical, signed and grouped integer domain.
Output: one preferred verbalization for explicit grammatical features.

- Cases: nom, gen, dat, acc, ins, loc.
- Genders: m, f, n (final non-magnitude triad).
- Magnitude coefficients use their own gender; all components inflect in oblique cases.
- Existing exact-thousand omission policy applies in all supported cases.
- Accusative takes explicit animacy (animate/inanimate). Terminal one to four
  follow the selected accusative paradigm; five and above use the nominative-like
  alternative. For compounds the terminal digit rule applies outside teens;
  magnitude coefficients remain inanimate, with accusative noun agreement.
  This is a deterministic reading policy, not exhaustive grammatical coverage.
- Vocative, plural-only nouns, collective numerals and alternative forms are deferred.
- Signs retain literal spoken prefixes. Contextual inference is out of scope.
- Existing sentence classifier and NeMo API remain unchanged.

The TSVs store lexical atoms and magnitude noun paradigms, not full integers.
Each oblique atom has one selected form; other normative variants may be valid.
Linguistic reference: Ukrainian Orthography, section 105:
https://newpravopys.mova.info/pravopys.aspx?SectionID=3834
and 2026 official edition:
https://mon.gov.ua/static-objects/mon/sites/1/zagalna%20serednya/Pravopys.2019/ukrayinskii-pravopis-oficiine-vidannia-2026.pdf
. Lexical selections and compound agreement need local Ukrainian validation.

## Example

```python
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.cardinal import cardinal_graph

g = cardinal_graph(case="gen", gender="f")
assert rewrite.one_top_rewrite("21", g) == "двадцяти однієї"
```

Run `python scripts/run_tests.py` after syncing the overlay. Explicit comparisons
appear in the CSV under feature-specific test kinds. No independent TEST data
changed. Next: non-deterministic candidate generation and ranking.
