# P1.2 temporal and digit context

The opt-in runtime flag `temporal_digit_context` resolves complete numeric spans
using nearby source text. Enable it alongside the P1.1 hybrid configuration.
The CLI flag is `--temporal-digit-context`. It requires
`hybrid_spacy_pll`.

- Clock cues select TIME for valid 24-hour readings.
- Explicit duration units select HM, MS or HMS. A two-field duration without
  a stated unit order is left to the existing selector.
- Explicit digit instructions select DIGIT. Requested fixed-size or input
  grouping uses the existing digit-sequence grammar.
- Neighboring numbers, sentence boundaries, negation, copy instructions,
  protected spans and existing field labels constrain the new decisions.
  Unresolved cases retain the existing selector's behavior.

The resolver uses exact primary spans and existing grammar hypotheses.
A sentence-final mark included in an unclassified digit span is preserved.
No dataset labels or external model training are used by the resolver.

Tests are in `tests/test_temporal_digit_context.py`. Results should be
evaluated on the same DEV inputs and P1.1 configuration with only this flag
enabled. Fractional seconds, timezone offsets and range realization remain
outside this resolver's scope.
