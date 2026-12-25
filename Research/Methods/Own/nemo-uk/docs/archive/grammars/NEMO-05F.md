# NEMO-05F — DATE, TIME, DURATION

## Contract

All runtime transduction uses Pynini/OpenFst. Register each graph in
numeric_grammars.GRAMMARS; share raw classification and deterministic/candidate
verbalization. Temporal fields use finite domains; there is no enumeration of
complete dates, clock times or durations.

- DATE: Gregorian years 1000–9999, D.MM.YYYY / DD.MM.YYYY and YYYY-MM-DD.
  Day and month validity includes leap years and century rules. Local reading:
  neuter nominative ordinal day, genitive month, masculine genitive ordinal year.
  ISO uses year-first reading (year in nominative, then day and month).
  Dates with slashes, abbreviated years, textual months, date ranges and
  contextual date inflection are not included.
- TIME: HH:MM or HH:MM:SS, 00–23 hours, 00–59 minutes/seconds. Feminine ordinal
  hour, feminine cardinal quantities for minute/second. Midnight uses
  нульова година; explicitly written zero fields remain spoken.
  No 24:00, AM/PM, time zones, 12-hour or contextual readings.
- DURATION: unsigned integer quantities with explicit hour/minute/second aliases.
  One to three components in descending order without duplicates.
  Quantity agreement uses the existing shared module. No carry, conversion,
  fractional duration or colon-based duration. Internal dotted aliases deferred.
  Guard protects unsupported values and reversed/repeated units where matched.
- All three have one default candidate in this iteration. Context-specific
  alternatives and segmentation ambiguity are deferred.
- Existing regression expectations for supported dates/times intentionally
  change; independent TEST dataset untouched. Prior revision 679a91d retained.

References: Unicode CLDR 48 Ukrainian locale data
https://unicode.org/cldr/charts/48/summary/uk.html ;
Ukrainian date/time numeral usage https://ua.izzi.digital/DOS/490717/696658.html .
These are format and linguistic references, not a claim of complete compliance.

Run python scripts/run_tests.py after syncing the overlay. Use
python scripts/sentence_candidates.py 'Дата 13.12.2026, час 09:30.' --show-tags .
