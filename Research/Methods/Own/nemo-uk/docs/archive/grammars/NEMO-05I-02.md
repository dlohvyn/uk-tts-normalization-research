# NEMO-05I-02 — FRACTION and DIGIT primitives

Sources: approved Baseline v1.0, classes/FRACTION.md §§2–4,
classes/DIGIT.md §§2–4. This batch extends grammar domains, not the taxonomy.

## FRACTION

Strict/simplify: formal structure-preserving output. Simple numerator
0..999999999999 and denominator 1..9999. Positive mixed whole part up to
999999999999; proper fractional part with 1..999 numerator/denominator.
The mixed limit is an explicit implementation decision to bound compilation
of the finite-state comparator. Nonstandard mixed numbers are unresolved,
not simplified into a different representation.

All 19 complete vulgar characters, U+2044 and superscript/subscript fractions
are mapped compositionally. Mixed separators: exactly one SPACE/NBSP/NNBSP/
Word Joiner or compact form only for distinguishable glyphs. No NFKC over
the raw span. Signs apply to the full expression. Common fraction 21/2
is not mixed. No fraction reduction, natural alternatives, scale or ranges.
Comparison uses digit lengths and first differing position, not floating-point
arithmetic or a lookup table of complete fractions.

Strict MEASURE reuses the new formal fraction relation. MONEY/DURATION,
scales and other recognized unsupported fraction compounds are guarded,
not silently split. Existing LEGACY grammars remain unchanged.
No policy-specific offsets, class alternatives, or linguistic certification.

## DIGIT

Explicit shared reading API: digit_sequence_graph(), grouped_digit_graph(),
read_digit_sequence(). 1..32 ASCII digits total, horizontal separators (space,
NBSP, NNBSP) between nonempty groups. Default DIGIT_BY_DIGIT. Grouped mode
requires explicit PRESERVE_INPUT, FIXED_SIZE (1..3, LTR/RTL) or CUSTOM
(lengths 1..3, exact total). Fixed/custom disregard written grouping; preserve
input rejects groups >3. All-zero groups and leading zeros read individually,
remaining nonzero portion uses CARDINAL. No padding or dropping digits.
Explicit API does not alter automatic DIGIT classification; contextual selection
and the leading-zero heuristic remain outstanding.

## Verification

python scripts/run_tests.py
python scripts/sentence_candidates.py '2½ кг' --profile strict --show-tags
python scripts/digit_sequence.py '001234' --strategy FIXED_SIZE --group-size 3
python scripts/digit_sequence.py '12345' --strategy FIXED_SIZE --group-size 2 --direction RIGHT_TO_LEFT
python scripts/digit_sequence.py '123456' --strategy CUSTOM --custom-groups 1 2 3

No independent TEST changes, no extra dependencies. Runtime verification
pending. The prior c76c37a revision passed 679/679 tests on Darwin arm64.
Next: NEMO-05I-03 shared scale and range composition, after validation.
