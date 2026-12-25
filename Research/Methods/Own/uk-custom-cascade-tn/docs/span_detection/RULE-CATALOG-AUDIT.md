# Span Detection v2 Rule Catalog Audit

**Audit date:** 2026-12-09  
**Initial audit revision:** 79dd250 · **Follow-up tasks:** RE-06 through RE-14
**Design baseline:** Span Detection Design Specification 1.1; C01–C36, P01–P53, R01–R12  
**Scope:** static audit of built-in v2 anchors, composition rules, features, resources, forms, matchers, conditions, candidate projection, and tests, with later task-specific updates and paired DEV evaluations.

## Scope and method

The audit inspected the v2 package in **src/tts_frontend/normalization/span_detection/**, its specification, contracts and decisions, all tests in **tests/text_normalization/span_detection/**, the DEV evaluator and saved evaluations under **experiments/span-detection/**, and the TTS Frontend management backlog, traceability and verification records.

The current default catalog contains **19 anchor rules**, **230 composition rules**, **4 feature providers**, and **30 resources**. The default runtime selects rule sets common and uk, and feature sets common, structural and uk. English rules and features are registered but opt in through en. All 230 composition rules produce composable hypotheses. 65 are explicitly non-candidates and serve as intermediate structures. The built-in form registry has 88 forms.

The paired DEV comparison uses only each approved record's original_text as detector input. Gold intervals are read after detection for scoring; they are not provided to either detector. The approved DEV SHA-256 is 75fb9f8093de880863380f0a5f4bd4d578cce568cff607ff3eec873dd4c7bbb9.

## Catalog-wide execution semantics

Atomic nodes have type DIGIT, WORD or SYMBOL. Composition produces SEQUENCE nodes. A matcher first restricts node type and then applies its node conditions to the selected atomic node or selected SEQUENCE derivation. The built-in composition conditions apply to the full ordered operand tuple. Conditions inspect exact source slices and gaps; tokenization, features and rules leave the input string unchanged.

All anchor priorities default to 0. Composition priorities are 0 except common.date_direct (110) and common.decimal (100); registry order is descending priority, then rule ID.

Common matcher helpers used below:

| Helper | Match contract |
|---|---|
| Literal | A SYMBOL whose exact surface is in the supplied literal set. |
| Shape | A full-string regular-expression match, not a search within the token. |
| Known | A WORD present in every named resource; optional case folding is explicitly called out. |
| Hypothesis | A SEQUENCE whose selected derivation has one of the named form values. |
| Numeric | DIGIT; a SEQUENCE with form decimal, grouped, leading_zero_sequence, slash_fraction, mixed_fraction, superscript_number, subscript_number, signed_number, or optionally numeric_range; or a SYMBOL/WORD with fraction, roman_value, superscript digit, or subscript digit. |
| Measurement amount | Numeric plus numeric_range; signed numbers remain accepted. |
| Length | A DIGIT whose surface has one of the listed code-point lengths. |
| No gaps | Every source substring between consecutive operands is empty. |
| Required whitespace | Every selected gap is nonempty whitespace. Configured hard boundaries still apply. |
| Tight or horizontal | A gap is empty or contains only tabs and Unicode Zs characters. Initials use this policy. |
| Directional attachment | The gap before, after, or on both sides of a connector must be empty. See [connector policies](CONNECTORS.md) for glyph sets and examples. |

The catalog does not perform semiotic classification. Form attributes identify structural hypotheses only. Static composition attributes always include form; quoted-literal prefixes, duration structures, punctuation grouping, and electronic tails add dynamic attributes.

## Feature providers and resources

| Provider ID / set | Produced features and implementation | Dependencies and current rule consumers |
|---|---|---|
| common.surface / common | length is source-slice code-point length. script is selected from a fixed set of Unicode script-extension patterns; nonletters yield Zyyy or Zinh and unsupported/mixed scripts yield Zzzz. | No built-in rule declares these keys. They remain available on token snapshots. No resource dependency. |
| structural.unicode / structural | unicode_categories, case, ascii_digits, fullwidth_digits, roman_value, fraction, superscript, subscript, digit_value. Roman numeral compatibility normalization is local to feature extraction; vulgar fractions use Unicode numeric values; source text is preserved. | roman_value, fraction, superscript and subscript feed common.numeric_form_anchor; superscript feeds common.math_superscript; superscript/subscript and digit_value feed numeric composition. Case feeds uk.uppercase_consonants. unicode_categories, ascii_digits and fullwidth_digits have no built-in rule consumer. No resources. |
| uk.letters / uk | On WORDs fully present in the Ukrainian alphabet, emits uk.has_vowels and uk.consonant_only. | Requires uk.alphabet and uk.vowels; uk.consonant_only feeds uk.uppercase_consonants. uk.has_vowels has no direct rule consumer. |
| en.letters / en | English equivalent, emitting en.has_vowels and en.consonant_only. | Requires en.alphabet and en.vowels. No built-in English anchor rule consumes either key. Provider and rules are opt-in. |

| Resource | Contents | Consumers |
|---|---|---|
| uk.alphabet, uk.vowels | Alphabet: абвгґдежзийіїклмнопрстуфхцчшщьюяє. Vowels: аеєиіїоуяю. | uk.letters feature provider. |
| uk.abbreviations (34 entries) | Listed Ukrainian and Latin initialisms such as НБУ, ДНК, API, and PDF. | uk.known_abbreviation uses exact case-sensitive membership. |
| uk.dotted_abbreviations | 34 stems including проф, зав, обл, абз, розд, and тел. | uk.dotted_abbreviation_anchor and uk.abbreviation_period match case-insensitively. |
| uk.address_street_markers, uk.address_locality_markers, uk.address_building_markers, uk.address_unit_markers, uk.address_postal_markers, uk.address_postal_prefixes | Ukrainian address-type vocabulary for streets/localities, buildings, apartments/offices/rooms, and postal markers; no street or locality names. | uk.address_marker and `uk.address_*` composition rules; case-folded. |
| uk.units, uk.currencies | Units: г, кг, м, мм, см, км, мг, л, мл. Currencies: грн, коп. | uk.measurement, uk.money; exact case-sensitive membership. |
| uk.quantity_units, uk.quantity_currencies, uk.magnitude_modifiers, uk.dotted_magnitude_modifiers | Ukrainian unit symbols and inflected names, currency words, magnitude forms with numeric scales, and abbreviations that may take an attached period. | Quantity unit, currency-word, magnitude, range, rate, compound and dimension rules; case-folded. |
| uk.ordinal_suffixes | 17 entries: й, ий, а, я, го, му, м, х, ого, ому, ій, ю, ою, ої, ї, тє, ту. | uk.ordinal_suffix; exact case-sensitive membership. |
| uk.calendar_months, uk.year_markers | Genitive Ukrainian month names and written year labels. | Ukrainian temporal rules use case-folded entries. |
| uk.duration_units | Ranked unit abbreviations, base forms and inflections. Examples by rank: rank 7 р, рік, року, роки, років; rank 6 міс, місяць, місяці, місяців; rank 5 тиждень, тижні, тижнів; rank 4 доба, добу, доби, діб, день, дня, дні, днів; rank 3 год, година, години, годин, годину; rank 2 хв, хвилина, хвилини, хвилин, хвилину; rank 1 с, сек, секунда, секунди, секунд, секунду; rank 0 мс. | uk.duration_unit, uk.dotted_duration_unit, uk.duration_extend; matching is case-folded. |
| uk.dotted_duration_units | 5 entries: р, міс, год, хв, сек. | uk.dotted_duration_unit, together with uk.duration_units; case-folded. |
| en.alphabet, en.vowels | Alphabet: abcdefghijklmnopqrstuvwxyz. Vowels: aeiou. | en.letters feature provider. |
| en.units, en.currencies | Units: kg, km, cm, ml. Currencies: USD, GBP. | en.measurement, en.money; exact case-sensitive membership. |
| en.quantity_units, en.quantity_currencies, en.magnitude_modifiers, en.dotted_magnitude_modifiers | English unit names and inflections, currency words, and thousand/million/billion/trillion forms with numeric scales. No dotted modifier is currently enabled. | Opt-in English quantity unit, currency-word, magnitude, range, rate, compound and dimension rules; lexical matching is case-folded for magnitude modifiers. |
| common.currency_codes | 35 common uppercase currency codes, including EUR, GBP, UAH and USD. | Prefix/suffix currency-code and currency-range rules; exact case-sensitive membership. |

All resource keys are declared by an active built-in rule or feature provider when their set is selected. The catalogs are deliberately finite and exact-match based; they are not general dictionaries. Quantity resource policy and limitations are recorded in [Quantity Structural Rules](QUANTITY-STRUCTURES.md).

## Built-in anchor inventory

For each anchor, output gives anchor type, candidate flag and declared dependencies. `AnchorRule` has no separate composable flag: atomic graph nodes are composable by default, and the anchor's candidate flag is aggregated from matching rules. Atomic anchors do not produce a structural form. The current 195 composition rules emit composable nodes; 57 are explicitly non-candidate helpers, as listed in the composition inventory.

| Rule ID / set | Purpose and matcher | Output and dependencies | Examples (+ / −) | Existing coverage |
|---|---|---|---|---|
| common.digit_anchor / common | Numeric seed; any DIGIT, no node condition. | PRIMARY, candidate=true. | 42 / слово. | test_catalog_example_in_context; Unicode digit token assertions in test_unicode_tokens_features_and_exact_source. |
| common.email_anchor / common | Electronic-structure seed; SYMBOL exactly @. | SECONDARY, candidate=false. | @ in user@example.com / user @ example.com has no adjacent address path. | test_catalog_example_in_context; negative spacing in test_negative_cases_and_explicit_protection. |
| common.identifier_label_anchor / common | Identifier label seed; WORD matching ASCII [A-Z]{1,6}. | SECONDARY, candidate=false. | ABC / lowercase abc or mixed-script ABС. | test_letter_identifier_uses_secondary_anchors, catalog AB-123-CD and near-miss cases. |
| common.initials_anchor / common | Dotted initial seed; WORD is one uppercase Unicode letter plus combining marks and the next source character is a period. | SECONDARY, candidate=false. | О. / О . or о. | Positive and negative initial-run cases in test_dotted_initials_exclude_the_surname and test_initials_require_two_complete_dotted_letters_in_one_region. |
| common.math_operator_anchor / common | Math seed; SYMBOL in + - − × * ÷ / = < > ≤ ≥ ≠ ≈ ^. | SECONDARY, candidate=false. | + / comma. | Arithmetic examples in test_ported_rule_creates_exact_candidate and test_arithmetic_chain_keeps_one_derivation_and_selected_children. |
| common.numeric_form_anchor / common | Numeric Unicode form seed; WORD or SYMBOL with at least one of fraction, roman_value, superscript, subscript. | PRIMARY, candidate=true; requires features roman_value, fraction, superscript, subscript. | ½, XXI, ², ₄ / ordinary слово. | test_unicode_tokens_features_and_exact_source; Unicode script fraction examples. |
| common.quoted_literal_seed / common | Seed inside a quote; an atomic SYMBOL/DIGIT must be a literal piece directly after a recognized opener. A derived quoted_literal_prefix is accepted using its stored closer offset. | SECONDARY, candidate=false. | # in «#1️⃣» / unquoted #. | Quoted-literal positive/negative cases in test_quoted_literal_covers_the_entire_payload and test_quoted_literals_require_complete_payload_and_quote_context. |
| common.quoted_literal_single / common | Single-atom quoted literal; SYMBOL whose exact atom is the complete payload between a recognized quote pair. | PRIMARY, candidate=true. | # in «#» / # without the quoted context. | Quoted-literal tests; full payload offsets and single-symbol cases asserted. |
| uk.dotted_abbreviation_anchor / uk | Seed for a dictionary-listed dotted abbreviation; WORD in uk.dotted_abbreviations, case-folded. | SECONDARY, candidate=false; requires resource uk.dotted_abbreviations. | проф in проф. / текст. | test_ported_rule_creates_exact_candidate for проф. |
| uk.address_marker / uk | Seed for a WORD present in any Ukrainian address-marker or postal-prefix resource. | SECONDARY, candidate=false; requires the six uk.address_* resources. | просп in просп. / unlisted street-type word. | Address marker, name and composite cases in test_addresses.py. |
| uk.known_abbreviation / uk | Standalone known abbreviation; WORD exactly in uk.abbreviations. | PRIMARY, candidate=true; requires uk.abbreviations. | ВМС / unlisted УКРАЇНА. | Catalog acronym example; no per-rule inventory assertion. |
| uk.explicit_letter_label / uk | Single letter or short uppercase label following an explicit Ukrainian label cue. | PRIMARY, candidate=true. | літера А / варіант новий. | Custom priority-class regression. |
| uk.explicit_symbol / uk | Listed standalone symbol after a Ukrainian symbol cue or command. | PRIMARY, candidate=true. | Натисніть #. / #новини. | TN-I09 public cascade coverage. |
| uk.uppercase_consonants / uk | Additional uppercase candidate; WORD has structural case=upper and Ukrainian consonant_only=true. | SECONDARY, candidate=true; requires case and uk.consonant_only. | ВМС / МОН (contains a Ukrainian vowel). | Feature/opt-in infrastructure is tested; no direct assertion isolates this rule. |
| common.domain_dot_anchor / common | Tight dot with word/digit characters on each accessible side. | SECONDARY, candidate=false. | example.com / an isolated period. | Domain composition and protection tests. |
| common.email_local_anchor / common | Letter/digit atom immediately before an ASCII at sign. | SECONDARY, candidate=false. | tag in user+tag@example.com / tag @example.com. | Email composition tests. |
| common.ipv6_colon_anchor / common | Exact colon. Seeds IP fields and scheme composition. | SECONDARY, candidate=false. | ::1 / isolated colon without a composition. | IP and URL authority tests. |
| common.file_backslash_anchor / common | Exact backslash. | SECONDARY, candidate=false. | C:\data / isolated backslash without a composition. | File root tests. |
| common.hashtag_anchor / common | Exact hash marker. | SECONDARY, candidate=false. | #topic / an isolated hash. | Social marker and boundary tests. |

## Built-in composition inventory

Notation: D = DIGIT, W = WORD, S = SYMBOL, Q = SEQUENCE. Q(form) requires that selected derivation's form. Every rule below emits a composable SEQUENCE. Candidate=true is the default except where explicitly marked false. Static output attributes are form=<value>; dynamic attributes are listed separately. Rule dependencies are feature/resource dependencies; structural predecessors are listed in the dependency map below. Positive/negative examples are matcher-oriented audit examples, not new test executions.

| Rule ID / set | Family; accepted operand types/forms and conditions | Output and dependencies | Examples (+ / −) | Existing test coverage |
|---|---|---|---|---|
| common.date_direct / common | Date: D(1–2), period, D(1–2), period, D(4); no gaps; _date validates day 1–31, month 1–12 and positive year. | numeric_date; candidate=true; priority 110. | 12.05.2026 / 32.05.2026. | test_overlap_and_alternative_date_provenance asserts all three date derivations. |
| common.decimal / common | Comma decimal: D, comma, D; no gaps. | decimal; candidate=true; priority 100. | 12,50 / 12, 50. | Surface-level coverage in test_catalog_example_in_context. |
| common.colon_pair / common | Two colon fields: D length 1–3, colon, then D or Q whose surface matches 1–2 digits with optional .digits; a Q must be decimal. No extra gap or value-range check. | colon_fields; candidate=true. | 12:30, 125:09.125 / 12:300. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.colon_range / common | Q(colon_fields), hyphen/en dash/em dash, Q(colon_fields); no extra guard. | colon_range; candidate=true. | 08:05–18:45 / 12–18. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.colon_triple / common | Three colon fields: D(1–3), colon, D(1–2), colon, final D or decimal Q matching 1–2 digits optionally followed by .digits; no value-range or gap check. | colon_fields; candidate=true. | 01:02:03 / 01:123:03. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.date_left_pair / common | Q(dot_pair), period, D(4); no gaps and _date. | numeric_date; candidate=true. | 12.05.2026 / 32.05.2026. | test_overlap_and_alternative_date_provenance. |
| common.date_right_pair / common | D(1–2), period, Q(dot_pair); no gaps and _date. | numeric_date; candidate=true. | 12.05.2026 / 12.32.2026. | test_overlap_and_alternative_date_provenance. |
| common.dot_decimal / common | Candidate dot decimal: D, period, D; no gaps and `_isolated_dot_decimal` rejects a pair adjacent to another dot-plus-digit field unless separated by a hard/protected boundary. | decimal; candidate=true. | 3.14 / 2.3 inside 1.2.3 as a projected candidate. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.dot_pair / common | D, period, D; no gaps. Intermediate dotted numeric pair without decimal/date interpretation. | dot_pair; candidate=false. | 05.2026 inside 12.05.2026 / 1,2. | test_overlap_and_alternative_date_provenance checks its selected provenance. |
| common.dot_decimal_hypothesis / common | D, period, D; no gaps; accepts only pairs rejected by `_isolated_dot_decimal`. | decimal; candidate=false, composable. | 2.3 inside 1.2.3 / isolated 3.14 as a noncandidate. | test_dotted_decimal_hypotheses_are_not_suppressed_by_adjacent_fields and test_overlap_and_alternative_date_provenance assert the retained derivation and candidate flag. |
| common.group_extend / common | Q(grouped) without `grouping_separator`, D of length 3; gap is nonempty whitespace. | grouped; candidate=true. | 1 250 000 / 1,250 000 as mixed grouping. | Grouped number surface in test_catalog_example_in_context; mixed-separator rejection in test_numeric_structures_reject_malformed_or_attached_near_misses. |
| common.group_pair / common | D of length 1–3, D of length 3; every gap nonempty. | grouped; candidate=true. | 1 250 / 12 50. | Grouped number surface in test_catalog_example_in_context. |
| common.group_punctuated_extend / common | Q(grouped), the same punctuation separator recorded on the grouped hypothesis, D of length 3; no gaps. | grouped; candidate=true; builder adds optional `grouping_separator`. | 1,250,000 / 1,250.000 as a repeated same-separator group. | Rule ID asserted for 1,250,000; separator consistency asserted by structural/ambiguous numeric tests. |
| common.group_punctuated_pair / common | D of length 1–3, comma/dot/underscore/apostrophe separator, D of length 3; no gaps. Builder records the separator. | grouped; candidate=true; optional `grouping_separator`. | 1_250 and 1,250 / 1_25. A comma triple also retains common.decimal. | Rule ID and ambiguity asserted by test_ported_rule_creates_exact_candidate and test_numeric_punctuation_keeps_grouping_and_decimal_hypotheses. |
| common.grouped_decimal / common | Q(grouped), comma or period, D; no gaps; when the grouping hypothesis records a punctuation separator, the decimal separator must differ. | decimal; candidate=true. | 56 789,01, 12,345.06, 12.345,06 / 1,250,000 as a same-separator decimal extension. | Rule ID asserted in test_ported_rule_creates_exact_candidate and mixed punctuation tests. |
| common.leading_decimal / common | Dot or comma + D; no gaps; the preceding source character cannot be alphanumeric, dot, underscore or comma. | decimal; candidate=true. | .5, ,5 / x.5. | Rule ID asserted for both leading separators; attached near miss tested. |
| common.leading_zero_extend / common | Q(leading_zero_sequence) + D with a nonempty whitespace gap. | leading_zero_sequence; candidate=true. | 00 42 17 / 00 42, 17. | Exercised through registered form/producer tests; no isolated extension assertion. |
| common.leading_zero_pair / common | D + D with a nonempty whitespace gap; the left field must start with 0. | leading_zero_sequence; candidate=true. | 00 42 / 12 42. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.hyphenated_identifier / common | W uppercase Latin/Cyrillic label (1–6), hyphen, D, hyphen, W label under the same matcher; no gaps. | identifier; candidate=true. | AB-123-CD / ab-123-CD. | Catalog surface example; not asserted by rule ID. |
| common.hyphenated_letter_identifier / common | W ASCII uppercase label (1–6), hyphen, W label; no gaps. | identifier; candidate=true. | ABC-XYZ / ABC - XYZ or mixed-script ABС-XYZ. | test_letter_identifier_uses_secondary_anchors and test_new_catalog_rules_reject_near_misses. |
| common.initials_join / common | Q(initials_prefix or a run-start dotted_initial), Q(dotted_initial); horizontal gap and no following dotted initial in the same run. | initials; candidate=true. | О. М. / single О. | test_dotted_initials_exclude_the_surname, hard-boundary and negative initial tests. |
| common.initials_part / common | W uppercase Unicode initial plus combining marks, immediately followed by a period; no gap. | dotted_initial; candidate=false. | О. / о. or О . | Positive and negative initial tests. |
| common.initials_prefix / common | Q(run-start initials_prefix or dotted_initial), Q(dotted_initial); horizontal gap; a following dotted initial must continue the same run. | initials_prefix; candidate=false. | The О. М. prefix of О. М. П. / a run ending at О. М. | test_dotted_initials_exclude_the_surname checks final run; prefix is exercised as provenance, not asserted directly. |
| common.math_binary / common | Numeric operand or Q(math_group/math_power/colon_fields), or a one-letter WORD; listed math operator; second matching operand. `_explicit_division` keeps tight D/D as a fraction-only hypothesis and permits the division hypothesis when whitespace is adjacent to the slash. | math_expression; candidate=true. | 2 + 3, 12 / 3, z + 2 / tight 12/3 as math. | Rule ID, slash ambiguity and z + 2 = 9 path asserted in numeric and ported-rule tests. |
| common.math_scientific / common | Tight numeric mantissa, Latin e/E, and unsigned exponent with complete token boundaries. | math_expression; candidate=true. | 2E6 / v2E6. | Custom priority-class regression. |
| common.math_scientific_signed / common | Tight scientific notation with an explicit exponent sign. | math_expression; candidate=true. | 1,20E+06 / 1,20E +06. | Custom priority-class regression. |
| common.math_extend / common | Q(math_expression), listed operator, accepted math operand; _explicit_division. | math_expression; candidate=true. | 2 + 3 + 4 / 2 +. | test_arithmetic_chain_keeps_one_derivation_and_selected_children; catalog math extension example. |
| common.math_group / common | Matching opener parenthesis/bracket/brace, Q(math_expression), matching closer. | math_group; candidate=true. | (2 + 3) / (2 + 3]. | Valid math-group route in catalog math example; mismatch in test_ported_rules_reject_invalid_compositions. |
| common.math_superscript / common | Accepted math operand, adjacent SYMBOL with superscript=true or Q(superscript_number); no gaps. | math_power; candidate=true; requires superscript. | 7², x¹² / 7 ². | Single-digit rule ID asserted in test_ported_rule_creates_exact_candidate; multi-digit form is exercised by structural and numeric tests. |
| common.mixed_glyph_fraction / common | D followed by SYMBOL with fraction feature; no gap condition. | mixed_fraction; candidate=true; requires fraction. | 3¾ / 3 kg. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.mixed_slash_fraction / common | D followed by Q(slash_fraction); every gap nonempty. | mixed_fraction; candidate=true. | 7 3/8 / 7 3. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.numbered_identifier / common | W or S exactly N or №, followed by D; no gap restriction. | numbered_identifier; candidate=true. | № 37 / lowercase n 37. | Exercised as a child of the extended form; no direct form assertion. |
| common.numbered_identifier_extend / common | Q(numbered_identifier), hyphen or slash, D; no gaps. | numbered_identifier; candidate=true. | № 37/22/19 / № 37 /22. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.percent / common | Measurement amount (numeric or numeric_range), then percent sign; no additional gap restriction. | measurement; candidate=true. | 2–3 % / 3 кг. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.quoted_literal_join / common | Quoted-literal seed or Q(quoted_literal_prefix), then a SYMBOL/DIGIT literal piece; no gaps and right edge equals closing quote offset. | quoted_literal; candidate=true. | «#», «👍🏽» / mismatched «😊”. | Full payload, exact offsets, provenance and invalid context in quoted-literal tests. |
| common.quoted_literal_prefix / common | Same operand types as quoted_literal_join; no gaps and right edge is before closing quote. Builder carries closing_quote_offset. | quoted_literal_prefix; candidate=false. | Prefix # in «#1️⃣» / a prefix ending at the closer. | Prefix path exercised indirectly by multi-piece payload assertions. |
| common.range / common | Numeric, hyphen or en dash, numeric; no gap condition. | numeric_range; candidate=true. | 10–15 / 10/15. | Range surface in test_catalog_example_in_context; numeric-range child selected by measurement test. |
| common.short_model_code / common | Uppercase Latin/Cyrillic label (1–6), hyphen, D; no gaps. | identifier; candidate=true. | GH-042 / GH – 42. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.signed_number / common | Plus, hyphen or minus sign, followed by an unsigned numeric operand; no gaps; _unary_sign rejects a preceding alphanumeric or closing bracket unless at a boundary/start. | signed_number; candidate=true. | −13/16 / x-5. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.slash_fraction / common | D, slash or fraction slash, D; no gap guard. | slash_fraction; candidate=true. | 13 ⁄ 16, 12 / 3 / 12//3. | Rule ID asserted in test_ported_rule_creates_exact_candidate; 12//3 rejected in test_ported_rules_reject_invalid_compositions. |
| common.subscript_number / common | Adjacent subscript-digit SYMBOLs, or Q(subscript_number) plus another adjacent subscript digit; no gaps. | subscript_number; candidate=true. | ₃₄ / ₃ ₄. | Feature and producer-consumer coverage in test_unicode_tokens_features_and_exact_source and test_builtin_producers_and_consumers_resolve_to_registered_forms. |
| common.superscript_number / common | Adjacent superscript-digit SYMBOLs, or Q(superscript_number) plus another adjacent superscript digit; no gaps. | superscript_number; candidate=true. | ¹² / ¹ ². | Producer-consumer coverage and multi-digit composition exercised by Unicode fraction and math tests. |
| common.telephone_area / common | Tight parentheses around one short digit group. | telephone_area; candidate=false. | (044) / ( 044 ). | Telephone graph provenance. |
| common.telephone_groups_area_prefix / common | Short plus-prefixed signed number + parenthesized field. | telephone_groups; candidate=false. | +1 (202) / +1234(202). | International area code examples. |
| common.telephone_groups_space / common | Selected digit prefix or pair + horizontally separated digit group, with tight adjacency after a closing area parenthesis also allowed. | telephone_groups; candidate=true. | 0800 500 500 / 123 456 789. | Group and ambiguity examples. |
| common.telephone_groups_space_prefix / common | Same transition before a complete edge or qualifying shape. | telephone_groups; candidate=false. | +380 67 in +380 67 123 45 67. | International grouping examples. |
| common.telephone_groups_delimiter / common | Selected digit prefix or pair + tight telephone dash or dot + digit group. | telephone_groups; candidate=true. | 555-0147 / 12.05.2026. | Delimited group and numeric alternatives. |
| common.telephone_groups_delimiter_prefix / common | Same transition for an incomplete grouping. Bare dotted pairs reuse dot_pair. | telephone_groups; candidate=false. | +1-202 in +1-202-555-0147. | Telephone graph provenance. |
| common.telephone_extension / common | Compact or complete grouped body + extension word + digits. | telephone_extension; candidate=true. | 555-0147x007 / 12 34 ext 007. | Extension and ambiguity examples. |
| common.telephone_extension_dotted / common | Body + extension word with tight period + digits. | telephone_extension; candidate=true. | 1234 доб. 007 / 12 34 ext. 007. | Extension examples. |
| common.telephone_uri / common | Tight tel scheme, colon and global digit body at a complete edge. | telephone_uri; candidate=true. | tel:+380671234567 / tel: +380671234567. | URI examples and gaps. |
| common.telephone_uri_prefix / common | Tight tel scheme, colon and digit body followed by an attached semicolon. | telephone_uri; candidate=false. | tel:+1-202-555-0147 before ;ext=007. | URI graph provenance. |
| common.telephone_uri_context / common | Local URI prefix + tight phone-context parameter and complete value. | telephone_uri; candidate=true. | tel:0147;phone-context=example.com. | URI context examples. |
| common.telephone_uri_context_prefix / common | Local URI prefix + phone-context parameter followed by another attached semicolon. | telephone_uri; candidate=false. | tel:007;phone-context=+38044 before ;ext=000. | URI context and extension example. |
| common.telephone_uri_extension / common | Global URI prefix or local URI with context + tight ext parameter with digits. | telephone_uri; candidate=true. | tel:+1-202-555-0147;ext=007 / tel:+1-202-555-0147;ext=. | URI graph provenance. |
| common.unicode_script_fraction / common | Superscript digit/SUPERSCRIPT_NUMBER, fraction slash, subscript digit/SUBSCRIPT_NUMBER; no gaps. | slash_fraction; candidate=true. | ³⁄₄ and ¹²⁄₃₄ / ³/₄. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.version_field / common | Q(version_prefix or dotted_version), period, D; no gaps. | dotted_version; candidate=true. | v4.2.7 and v.1.2.3 / v. 1.2.3. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.version_prefix / common | WORD exactly v or V, then D; no gaps. | version_prefix; candidate=false. | v4 / v 4. | Exercised as child of the version-field test; intermediate candidate flag not asserted. |
| en.measurement / en | Measurement amount, then WORD in en.units; exact case-sensitive resource membership. | measurement; candidate=true; requires en.units. | 42 kg / 42 lb. | Opt-in English preset in test_en_feature_and_rule_presets_are_opt_in; uses kg. |
| en.money / en | Numeric operand, then WORD in en.currencies; exact case-sensitive membership. | money; candidate=true; requires en.currencies. | 42 USD / 42 EUR. | No direct positive or negative test. |
| uk.abbreviation_period / uk | WORD in uk.dotted_abbreviations, then period; no gaps; case-folded. | abbreviation; candidate=true; requires uk.dotted_abbreviations. | проф. / текст. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| uk.duration_unit / uk | Measurement amount, then WORD in uk.duration_units; case-folded. Builder adds last_unit_rank. | duration_part; candidate=true; requires uk.duration_units. | 3 дня / 3 днями. | Duration extension test exercises this as child; no isolated rule assertion. |
| uk.dotted_duration_unit / uk | Measurement amount, WORD in both duration resources, then period; gap before period must be empty, while amount/unit gap is unrestricted. Builder adds last_unit_rank. | duration_part; candidate=true; requires uk.duration_units and uk.dotted_duration_units. | 45 хв. / 45 хв . | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| uk.duration_extend / uk | Q(duration_part or duration) followed by another duration_part; left rank must be greater than right rank and the gap nonempty. Builder carries the rightmost rank. | duration; candidate=true. | 2 год 15 хв 30 с / 1 хв 2 год. | Rule ID asserted in test_ported_rule_creates_exact_candidate; reversed order rejected in test_ported_rules_reject_invalid_compositions. |
| uk.duration_range / uk | Q(duration_part or duration), hyphen/en dash, Q(duration_part or duration); no extra condition. | duration_range; candidate=true. | 35 хв–3 год / 35 хв–3. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| uk.measurement / uk | Measurement amount (includes numeric ranges), then WORD in uk.units; exact case-sensitive membership. | measurement; candidate=true; requires uk.units. | 12,50 кг, 10–15 кг / 12,50 lb. | Catalog example and test_measurement_uses_selected_numeric_range assert selected input derivation. |
| uk.money / uk | Numeric operand, then WORD in uk.currencies; exact case-sensitive membership. Unlike measurement, this does not set allow_range. | money; candidate=true; requires uk.currencies. | 250 грн / 250 кг. | Catalog surface example; no per-rule assertion. |
| uk.ordinal_suffix / uk | Numeric operand, hyphen, WORD in uk.ordinal_suffixes; no gaps; case-sensitive. | ordinal_suffix; candidate=true; requires uk.ordinal_suffixes. | 1 200-й / 3-зелений. | Rule ID asserted in test_ported_rule_creates_exact_candidate. |
| common.compact_identifier / common | Short uppercase Latin/Cyrillic W immediately followed by D at the full compact run boundary. | identifier; candidate=true. | A320, ПР320 / Тест42. | Identifier path and near-miss tests. |
| common.identifier_digit_label / common | D immediately followed by short uppercase Latin/Cyrillic W. | identifier_fragment; candidate=false. | 2O in H2O / 2 O. | Selected fragment provenance test. |
| common.identifier_fragment_extend / common | Q(identifier_fragment) plus an adjacent D or short uppercase Latin/Cyrillic W of the other atom type. | identifier_fragment; candidate=false. | 2D2 in R2D2 / 2D 2. | Identifier path and producer/consumer tests. |
| common.compact_identifier_suffix / common | Short uppercase Latin/Cyrillic W immediately followed by Q(identifier_fragment) at the full compact run boundary. | identifier; candidate=true. | H2O, B2B / H2 O. | Identifier path and selected fragment tests. |
| common.connected_identifier_suffix / common | Short uppercase Latin/Cyrillic W, hyphen or underscore, Q(identifier_fragment); no gaps. | identifier; candidate=true. | АB-123C / АB–123C. | Identifier path tests. |
| common.underscored_identifier / common | Short uppercase Latin/Cyrillic W, underscore, D; no gaps. | identifier; candidate=true. | АB_123 / АB_ 123. | Identifier path and near-miss tests. |
| common.dotted_version_prefix / common | W exactly v or V, dot, D; no gaps. | version_prefix; candidate=false. | v.1 in v.1.2.3 / v. 1. | Version path tests. |
| common.slash_pair / common | D of length 1, 2, or 4 on each side of a tight ASCII slash. | slash_pair; candidate=false. | 2026/12 / 2026 /12. | Neutral field sequence provenance tests. |
| common.numeric_field_sequence / common | Q(dot_pair/slash_pair), same separator, D. The first or last field has width four; the others have widths one or two. No gaps or value checks. | numeric_field_sequence; candidate=true. | 00.12.2026, 2026/12/09 / 2026/12.09. | Calendar and neutral hypothesis tests. |
| common.date_delimited / common | Same pair and separator grammar as numeric_field_sequence, with coarse calendar bounds. Accepts year-first dot/slash and year-last slash. | numeric_date; candidate=true. | 2026/12/09, 9/12/2026 / 2026/13/09. | Calendar and neutral hypothesis tests. |
| common.domain_host / common | Label + tight dot + alphabetic suffix or composed domain tail; bounded host width and accessible right edge. | domain_host; candidate=false. | sub.example.ua / sub..example.ua. | Electronic structure tests. |
| common.domain_label_double_hyphen / common | Atom + two tight hyphens + label in the same domain context. | domain_label; candidate=false. | xn--e1afmkfd.example / xn - -e1afmkfd.example. | Electronic structure tests. |
| common.domain_label_hyphen / common | Atom + tight hyphen + label; terminal dot before another field; width at most 63. | domain_label; candidate=false. | a-b.example / a -b.example. | Electronic structure tests. |
| common.domain_label_join / common | Attached letter/digit atom + label; terminal dot before another word/digit field; width at most 63. | domain_label; candidate=false. | node007.example / standalone ABC123. | Electronic structure tests. |
| common.domain_name / common | Same host pattern with conservative bare suffix membership and left-edge check. | domain_name; candidate=true. | example.com / report.csv. | Electronic structure tests. |
| common.email_core / common | Atom/local helper + tight @ + first host label. | email_core; candidate=false. | user@example / user @example. | Electronic structure tests. |
| common.email_domain_label / common | Email core + tight dot + alphabetic suffix or domain tail and complete edges. | email; candidate=true. | user@sub.example.ua / user@sub..example.ua. | Electronic structure tests. |
| common.email_ip_literal / common | Local part + tight @ + bracketed IP. | email; candidate=true. | info@[192.0.2.10] / info@[192.0.2.999]. | Electronic structure tests. |
| common.email_local_join / common | Atom + attached atom/local-part helper before @. | email_local_part; candidate=false. | user2@example.org / user 2@example.org as one local part. | Electronic structure tests. |
| common.email_local_prefix_address / common | Composed local part + tight @ + selected domain host, at start of local part. | email; candidate=true. | user.name+tag@example.com / a..b@example.com. | Electronic structure tests. |
| common.email_local_prefix_core / common | Atom + tight dot + email core. | email_core; candidate=false. | first.last@example / first. last@example as one core. | Electronic structure tests. |
| common.email_local_punctuated / common | Atom + local punctuation + atom/local helper tight before @. | email_local_part; candidate=false. | user+tag@example.com / user++tag@example.com. | Electronic structure tests. |
| common.file_path_absolute / common | Independent slash + tight path atom. Projects at a complete edge. | file_path plus closers; candidate=true. | /tmp/report.csv / a/b as a rooted path. | Electronic structure tests. |
| common.file_path_absolute_prefix / common | Independent slash + tight path atom. Retains an unfinished edge. | file_path plus closers; candidate=false. | /tmp/report.csv / a/b as a rooted path. | Electronic structure tests. |
| common.file_path_extend / common | Root or path + tight path atom; local delimiter and punctuation conditions. Projects at a complete edge. | file_path plus closers; candidate=true. | ./archive/03.txt / ./ archive/03.txt. | Electronic structure tests. |
| common.file_path_extend_prefix / common | Root or path + tight path atom; local delimiter and punctuation conditions. Retains an unfinished edge. | file_path plus closers; candidate=false. | ./archive/03.txt / ./ archive/03.txt. | Electronic structure tests. |
| common.file_root_drive / common | Independent ASCII drive letter + colon + tight slash or backslash. | file_path_root; candidate=false. | C:\data / C: \data. | Electronic structure tests. |
| common.file_root_home / common | Independent tilde + tight slash. | file_path_root; candidate=false. | ~/data / ~ /data. | Electronic structure tests. |
| common.file_root_parent / common | Independent double period + tight slash or backslash. | file_path_root; candidate=false. | ../archive / .. /archive. | Electronic structure tests. |
| common.file_root_relative / common | Independent period + tight slash or backslash. | file_path_root; candidate=false. | ./archive/03.txt / . /archive. | Electronic structure tests. |
| common.file_root_unc / common | Two tight backslashes at an independent root edge. | file_path_root; candidate=false. | \\server\share / split backslash markers. | Electronic structure tests. |
| common.file_root_uri / common | Independent file scheme + colon + tight slash. | file_path_root; candidate=false. | file:///tmp/report.csv / file: /tmp. | Electronic structure tests. |
| common.handle_dot / common | Handle + tight dot + word or digit field. Projects at a complete edge. | social_handle; candidate=true. | @first.last / @first. last as one handle. | Electronic structure tests. |
| common.handle_dot_prefix / common | Handle + tight dot + word or digit field. Retains an unfinished edge. | social_handle; candidate=false. | @first.last / @first. last as one handle. | Electronic structure tests. |
| common.handle_extend / common | Handle + tight word, digit, or underscore. Projects at a complete edge. | social_handle; candidate=true. | @user_007 / @user 007 as one handle. | Electronic structure tests. |
| common.handle_extend_prefix / common | Handle + tight word, digit, or underscore. Retains an unfinished edge. | social_handle; candidate=false. | @user_007 / @user 007 as one handle. | Electronic structure tests. |
| common.handle_start / common | Independent at sign + tight Unicode word atom. Projects at a complete edge. | social_handle; candidate=true. | @username / name@username. | Electronic structure tests. |
| common.handle_start_prefix / common | Independent at sign + tight Unicode word atom. Retains an unfinished edge. | social_handle; candidate=false. | @username / name@username. | Electronic structure tests. |
| common.hashtag_extend / common | Hashtag + tight text, underscore, or emoji continuation atom. Projects at a complete edge. | hashtag; candidate=true. | #новини_дня / #новини дня as one hashtag. | Electronic structure tests. |
| common.hashtag_extend_prefix / common | Hashtag + tight text, underscore, or emoji continuation atom. Retains an unfinished edge. | hashtag; candidate=false. | #новини_дня / #новини дня as one hashtag. | Electronic structure tests. |
| common.hashtag_start / common | Independent hash + tight Unicode text/digit or pictograph. Projects at a complete edge. | hashtag; candidate=true. | #topic / ##topic. | Electronic structure tests. |
| common.hashtag_start_prefix / common | Independent hash + tight Unicode text/digit or pictograph. Retains an unfinished edge. | hashtag; candidate=false. | #topic / ##topic. | Electronic structure tests. |
| common.ip_bracketed / common | Matching tight square brackets around an IP derivation. | ip_bracketed; candidate=false. | [2001:db8::1] / [2001:db8::1). | Electronic structure tests. |
| common.ip_hex_field / common | Adjacent hex atoms or hex field + hex atom, width at most four. | hex_field; candidate=false. | db8 / db 8. | Electronic structure tests. |
| common.ip_port / common | IPv4 or bracketed IP + tight colon + bounded port. | ip_endpoint; candidate=true. | [::1]:443 / [::1]:99999. | Electronic structure tests. |
| common.ip_prefix_length / common | IP + tight slash + IPv4/IPv6 prefix length within 32/128. | ip_prefix; candidate=true. | 192.0.2.0/24 / 192.0.2.0/33. | Electronic structure tests. |
| common.ipv4 / common | Two tight dot_pair operands joined by a dot. Four ASCII widths 1–3, octets ≤255, complete edges. | ipv4; candidate=true. | 192.168.0.1 / 192.168.0.999. | Electronic structure tests. |
| common.ipv6_after_compression / common | IPv6 prefix ending in double colon + adjacent hex or IPv4 field. Candidate passes the IPv6 parser and edge checks. | ipv6; candidate=true. | 2001:db8::1 / 2001:db8::G. | Electronic structure tests. |
| common.ipv6_after_compression_prefix / common | IPv6 prefix ending in double colon + adjacent hex or IPv4 field. Bounded helper retains the field sequence. | ipv6_sequence; candidate=false. | 2001:db8::1 / 2001:db8::G. | Electronic structure tests. |
| common.ipv6_compress / common | IPv6 prefix + tight double colon; left does not end in colon. Candidate passes the IPv6 parser and edge checks. | ipv6; candidate=true. | 2001:db8:0:1:: / 2001::db8::. | Electronic structure tests. |
| common.ipv6_compress_field / common | Hex field + tight double colon. Candidate passes the IPv6 parser and edge checks. | ipv6; candidate=true. | db8:: / db8:::1. | Electronic structure tests. |
| common.ipv6_compress_field_prefix / common | Hex field + tight double colon. Bounded helper retains the field sequence. | ipv6_sequence; candidate=false. | db8:: / db8:::1. | Electronic structure tests. |
| common.ipv6_compress_prefix / common | IPv6 prefix + tight double colon; left does not end in colon. Bounded helper retains the field sequence. | ipv6_sequence; candidate=false. | 2001:db8:0:1:: / 2001::db8::. | Electronic structure tests. |
| common.ipv6_compression / common | Two tight colons. Candidate passes the IPv6 parser and edge checks. | ipv6; candidate=true. | :: / : :. | Electronic structure tests. |
| common.ipv6_compression_prefix / common | Two tight colons. Bounded helper retains the field sequence. | ipv6_sequence; candidate=false. | :: / : :. | Electronic structure tests. |
| common.ipv6_extend / common | IPv6 prefix + tight colon + hex or IPv4 field; left does not end in colon. Candidate passes the IPv6 parser and edge checks. | ipv6; candidate=true. | 1:2:3:4:5:6:7:8 / 01:02:03 as a complete IPv6 address. | Electronic structure tests. |
| common.ipv6_extend_prefix / common | IPv6 prefix + tight colon + hex or IPv4 field; left does not end in colon. Bounded helper retains the field sequence. | ipv6_sequence; candidate=false. | 1:2:3:4:5:6:7:8 / 01:02:03 as a complete IPv6 address. | Electronic structure tests. |
| common.ipv6_pair_prefix / common | Hex field + tight colon + hex or IPv4 field; bounded helper. | ipv6_sequence; candidate=false. | 2001:db8 / 2001 : db8. | Electronic structure tests. |
| common.url_authority / common | Scheme + domain/IP/localhost. An attached numeric port requires the port path. Projects at a complete edge. | url_authority; candidate=true. | https://example.com / https://example..com. | Electronic structure tests. |
| common.url_authority_port / common | Scheme + host + tight colon and bounded decimal port. Projects at a complete edge. | url_authority; candidate=true. | http://example.org:8080 / http://example.org:99999. | Electronic structure tests. |
| common.url_authority_port_prefix / common | Scheme + host + tight colon and bounded decimal port. Retains an unfinished edge. | url_authority; candidate=false. | http://example.org:8080 / http://example.org:99999. | Electronic structure tests. |
| common.url_authority_prefix / common | Scheme + domain/IP/localhost. An attached numeric port requires the port path. Retains an unfinished edge. | url_authority; candidate=false. | https://example.com / https://example..com. | Electronic structure tests. |
| common.url_fragment_extend / common | URL fragment + tight fragment atom under local delimiter checks. Projects at a complete edge. | url_fragment plus closers; candidate=true. | example.com/#top / example.com/# top as a full fragment. | Electronic structure tests. |
| common.url_fragment_extend_prefix / common | URL fragment + tight fragment atom under local delimiter checks. Retains an unfinished edge. | url_fragment plus closers; candidate=false. | example.com/#top / example.com/# top as a full fragment. | Electronic structure tests. |
| common.url_fragment_start / common | Authority/domain/path/query + tight hash with payload evidence or prior slash. Projects at a complete edge. | url_fragment plus closers; candidate=true. | example.com/#top / example.com / #top. | Electronic structure tests. |
| common.url_fragment_start_prefix / common | Authority/domain/path/query + tight hash with payload evidence or prior slash. Retains an unfinished edge. | url_fragment plus closers; candidate=false. | example.com/#top / example.com / #top. | Electronic structure tests. |
| common.url_path_extend / common | URL path + tight path atom; local punctuation and delimiter checks. Projects at a complete edge. | url_path plus closers; candidate=true. | example.com/a_(b) / URL path with unmatched opening bracket as a complete path. | Electronic structure tests. |
| common.url_path_extend_prefix / common | URL path + tight path atom; local punctuation and delimiter checks. Retains an unfinished edge. | url_path plus closers; candidate=false. | example.com/a_(b) / URL path with unmatched opening bracket as a complete path. | Electronic structure tests. |
| common.url_path_start / common | Authority or bare domain + tight slash. Projects at a complete edge. | url_path plus closers; candidate=true. | https://example.com/ / https://example.com /. | Electronic structure tests. |
| common.url_path_start_prefix / common | Authority or bare domain + tight slash. Retains an unfinished edge. | url_path plus closers; candidate=false. | https://example.com/ / https://example.com /. | Electronic structure tests. |
| common.url_query_extend / common | URL query + tight nonseparator query atom. Projects at a complete edge. | url_query plus closers; candidate=true. | example.com/?q=uk / example.com/?q= uk as a full query. | Electronic structure tests. |
| common.url_query_extend_prefix / common | URL query + tight nonseparator query atom. Retains an unfinished edge. | url_query plus closers; candidate=false. | example.com/?q=uk / example.com/?q= uk as a full query. | Electronic structure tests. |
| common.url_query_parameter_separator / common | URL query + tight ampersand between parameter fields. Projects at a complete edge. | url_query plus closers; candidate=true. | example.com/?a=1&b=2 / example.com/?a=1 &b=2 as a full query. | Electronic structure tests. |
| common.url_query_parameter_separator_prefix / common | URL query + tight ampersand between parameter fields. Retains an unfinished edge. | url_query plus closers; candidate=false. | example.com/?a=1&b=2 / example.com/?a=1 &b=2 as a full query. | Electronic structure tests. |
| common.url_query_start / common | Authority/domain/path + tight question mark with payload evidence or prior slash. Projects at a complete edge. | url_query plus closers; candidate=true. | example.com/?q=x / example.com ?q=x. | Electronic structure tests. |
| common.url_query_start_prefix / common | Authority/domain/path + tight question mark with payload evidence or prior slash. Retains an unfinished edge. | url_query plus closers; candidate=false. | example.com/?q=x / example.com ?q=x. | Electronic structure tests. |
| common.url_query_value_separator / common | URL query + tight equals at a key/value boundary. Projects at a complete edge. | url_query plus closers; candidate=true. | example.com/?a=1 / example.com/?a =1 as a full query. | Electronic structure tests. |
| common.url_query_value_separator_prefix / common | URL query + tight equals at a key/value boundary. Retains an unfinished edge. | url_query plus closers; candidate=false. | example.com/?a=1 / example.com/?a =1 as a full query. | Electronic structure tests. |
| common.url_scheme / common | Supported scheme word + tight colon and two slashes. | url_scheme; candidate=false. | https:// / https:/. | Electronic structure tests. |
| common.quantity_currency_code_prefix / common | Known uppercase `common.currency_codes` WORD + numeric amount with a required horizontal gap; complete alphanumeric edge. | money; candidate=true; requires common.currency_codes. | USD 250 / USD250. | Quantity exact-boundary and code-spacing tests. |
| common.quantity_currency_code_suffix / common | Numeric amount + known uppercase currency code with a required horizontal gap; complete alphanumeric edge. | money; candidate=true; requires common.currency_codes. | 250 USD / 250USD. | Quantity exact-boundary and code-spacing tests. |
| common.quantity_currency_range_code_prefix / common | Known uppercase currency code + selected numeric_range with a required horizontal gap. | quantity_range; candidate=true; requires common.currency_codes. | USD 10–15 / USD10–15. | Quantity range cases. |
| common.quantity_currency_range_code_suffix / common | Selected numeric_range + known uppercase currency code with a required horizontal gap. | quantity_range; candidate=true; requires common.currency_codes. | 10–15 USD / 10–15USD. | Quantity range cases. |
| common.quantity_currency_range_symbol_prefix / common | Currency symbol + selected numeric_range with no gap. | quantity_range; candidate=true. | €10–15 / € 10–15. | Quantity range cases. |
| common.quantity_currency_range_symbol_suffix / common | Selected numeric_range + currency symbol, attached or horizontally separated. | quantity_range; candidate=true. | 10–15€ / 10–15 €. | Quantity range cases. |
| common.quantity_currency_signed_symbol_prefix / common | Unary sign + currency symbol + numeric amount; all gaps empty. | money; candidate=true. | −$250 / − $250. | Signed currency case. |
| common.quantity_currency_symbol_prefix / common | Currency symbol + numeric amount; all gaps empty and no adjacent alphanumeric edge. | money; candidate=true. | $250 / $ 250. | Prefix symbol cases. |
| common.quantity_currency_symbol_suffix / common | Numeric amount + currency symbol; attached or horizontally separated with clean alphanumeric edge. | money; candidate=true. | 100 € / 100 EUR. | Suffix symbol cases. |
| common.quantity_percent / common | Numeric amount + attached percent sign. | quantity; candidate=true. | 12% / 12 %. | Quantity and percent cases. |
| common.quantity_percent_range / common | Selected numeric_range + attached percent sign. | quantity_range; candidate=true. | 10–15% / 10–15 %. | Range/percent interaction cases. |
| common.quantity_temperature_scale / common | Numeric amount or range + degree sign + attached C/F/K WORD scale; the gap before the degree is tight or horizontal. | temperature; candidate=true. | 25 °C, 10–15 °C / 25 ° C. | Temperature cases. |
| common.quantity_temperature_symbol / common | Numeric amount or range + attached Unicode ℃, ℉ or K symbol. | temperature; candidate=true. | 25℃ / 25 ℃. | Temperature cases. |
| en.quantity_compound_unit / en | Numeric amount + case-sensitive `en.quantity_units` WORD + tight middle dot + known unit. | unit_compound; candidate=true; requires en.quantity_units. | 2 kg·m / 2 kg · m. | Opt-in English resource tests. |
| en.quantity_currency_word / en | Numeric amount or magnitude + horizontally separated case-sensitive English currency word. | money; candidate=true; requires en.quantity_currencies. | 2 million dollars / 2 trillion dogs. | Opt-in English currency test. |
| en.quantity_dimension / en | Numeric amount + `×` + numeric amount + known English unit; each gap is tight or horizontal. | dimension; candidate=true; requires en.quantity_units. | 20 × 30 cm / 20 + 30 cm. | Dimension/arithmetic interaction tests. |
| en.quantity_magnitude / en | Numeric amount + a real horizontal gap + case-folded English magnitude word; builder stores its scale. | magnitude; candidate=true; requires en.magnitude_modifiers. | 2 million / 2million. | Opt-in English magnitude test. |
| en.quantity_magnitude_dotted / en | Numeric amount + horizontal gap + WORD in `en.dotted_magnitude_modifiers` + attached period; builder stores its scale. | magnitude; candidate=true; requires en.magnitude_modifiers and en.dotted_magnitude_modifiers. | (No English entries) / `2 million.` as a magnitude candidate. | Empty dotted-modifier resource; punctuation exclusion test. |
| en.quantity_range_unit / en | Selected numeric_range + attached or horizontally separated case-sensitive English unit. | quantity_range; candidate=true; requires en.quantity_units. | 10–15 kg / 10–15 lb. | Shared-unit range tests. |
| en.quantity_unit / en | Numeric amount or magnitude + attached or horizontally separated case-sensitive English unit. | quantity; candidate=true; requires en.quantity_units. | 25 kilograms / 25 bananas. | Opt-in English quantity test. |
| en.quantity_unit_rate / en | Numeric amount + known unit, optional horizontal gap before it, tight slash, and tight second unit. | unit_rate; candidate=true; requires en.quantity_units. | 90 km/h / 90 km / h. | Rate and arithmetic interaction tests. |
| uk.quantity_compound_unit / uk | Numeric amount + case-folded Ukrainian unit + tight middle dot + known unit. | unit_compound; candidate=true; requires uk.quantity_units. | 2 кг·м / 2 кг · м. | Compound-unit cases. |
| uk.quantity_currency_word / uk | Numeric amount or magnitude + attached or horizontally separated case-folded Ukrainian currency word. | money; candidate=true; requires uk.quantity_currencies. | 2 млн грн, 250 гривнями / 2 мільйони котами. | Magnitude/currency and inflection cases. |
| uk.quantity_dimension / uk | Numeric amount + `×` + numeric amount + case-folded Ukrainian unit; each gap is tight or horizontal. | dimension; candidate=true; requires uk.quantity_units. | 20 × 30 см / 20 + 30 см. | Dimension/arithmetic interaction tests. |
| uk.quantity_magnitude / uk | Numeric amount + a real horizontal gap + case-folded Ukrainian magnitude word; builder stores its scale. | magnitude; candidate=true; requires uk.magnitude_modifiers. | 2 мільйони / 2млн. | Magnitude and inflection cases. |
| uk.quantity_magnitude_dotted / uk | Numeric amount + horizontal gap + case-folded listed magnitude abbreviation + attached period; builder stores its scale. | magnitude; candidate=true; requires uk.magnitude_modifiers and uk.dotted_magnitude_modifiers. | 2 тис. / 2 тис . | Dotted abbreviation case. |
| uk.quantity_range_unit / uk | Selected numeric_range + attached or horizontally separated case-folded Ukrainian unit. | quantity_range; candidate=true; requires uk.quantity_units. | 10–15 кг / 10–15 кілограми. | Shared-unit range and alternate measurement tests. |
| uk.quantity_unit / uk | Numeric amount or magnitude + attached or horizontally separated case-folded Ukrainian unit. | quantity; candidate=true; requires uk.quantity_units. | 25 кг, 25 кілограмами / 25 кілометрамика. | Unit-symbol and inflection cases. |
| uk.quantity_unit_rate / uk | Numeric amount + known Ukrainian unit, optional horizontal gap before it, tight slash, and tight second unit. | unit_rate; candidate=true; requires uk.quantity_units. | 90 км/год / 90 км / год. | Rate and duration interaction tests. |
| common.temporal_hyphen_date_year_first / common | Four-digit year before two short, tightly hyphenated fields. | numeric_field_sequence. | `2026-99-99` | Temporal regression tests. |
| common.temporal_hyphen_date_year_last / common | Two short fields before a four-digit year, tightly hyphenated. | numeric_field_sequence. | `09-12-2026` | Temporal regression tests. |
| common.temporal_date_range / common | Two numeric, lexical date or marked year hypotheses around a range dash. | date_range. | `3 липня–6 серпня` | Temporal regression tests. |
| common.temporal_colon_four_fields / common | Tight three-field colon hypothesis plus colon and digit field, at full colon-run edges. | colon_fields. | `00:01:02:03` | Temporal regression tests. |
| common.temporal_iso_time / common | Uppercase T and a tight hour/minute clock, optionally with seconds and fractional seconds. | iso_time. | `T14:30` | Temporal regression tests. |
| common.temporal_iso_datetime / common | Four-two-two hyphen date and attached ISO-like time. | iso_datetime. | `2026-12-09T14:30` | Temporal regression tests. |
| common.temporal_utc_offset / common | Tight sign and two two-digit colon fields. | utc_offset, candidate=false. | `+02:00` | Temporal regression tests. |
| common.temporal_named_offset / common | UTC or GMT and attached offset helper. | timezone. | `UTC+02:00` | Temporal regression tests. |
| common.temporal_iso_zoned_time / common | ISO-like time plus attached offset helper. | zoned_time. | `T14:30+02:00` | Temporal regression tests. |
| common.temporal_iso_zulu_time / common | ISO-like time plus attached uppercase Z. | zoned_time. | `T14:30Z` | Temporal regression tests. |
| common.temporal_iso_zoned_datetime / common | Four-two-two hyphen date and attached zoned time. | iso_datetime. | `2026-12-09T14:30Z` | Temporal regression tests. |
| common.temporal_named_zoned_clock / common | Two- or three-field clock and named offset. | zoned_time. | `9:25 UTC+02:00` | Temporal regression tests. |
| common.temporal_iso_range / common | Two ISO-like or zoned times around a range dash. | colon_range. | `T14:30–T15:30` | Temporal regression tests. |
| common.temporal_datetime_range / common | Two composed date-times around a range dash. | date_range. | `2026-12-09T14:30Z–2026-12-09T15:30Z` | Temporal regression tests. |
| uk.temporal_month_day / uk | One- or two-digit field and a spaced month from uk.calendar_months. | lexical_date. | `1 грудня` | Temporal regression tests. |
| uk.temporal_month_day_range / uk | Short-field numeric range and a shared spaced month from uk.calendar_months. | lexical_date. | `1–3 грудня` | Temporal regression tests. |
| uk.temporal_month_day_year / uk | Month-ending lexical date followed by a spaced four-digit field. | lexical_date. | `3 лютого 2031` | Temporal regression tests. |
| uk.temporal_year / uk | Four-digit field and spaced marker from uk.year_markers. | year_expression. | `2025 році` | Temporal regression tests. |
| uk.temporal_year_range / uk | Four-digit endpoint range and spaced marker from uk.year_markers. | year_expression. | `2024–2025 роках` | Temporal regression tests. |
| uk.temporal_year_dotted / uk | Four-digit field and year marker also in uk.dotted_duration_units, plus attached period. | year_expression. | `2026 р.` | Temporal regression tests. |
| uk.temporal_month_day_marked_year / uk | Month-ending lexical date and a spaced single marked year. | lexical_date. | `1–3 грудня 2026 р.` | Temporal regression tests. |
| uk.address_street_marker_dotted / uk | Known Ukrainian street marker WORD + attached period. | address_street_marker; candidate=false; requires uk.address_street_markers. | `просп.` / `xyz.` | test_addresses.py dotted marker cases. |
| uk.address_locality_marker_dotted / uk | Known Ukrainian locality marker WORD + attached period. | address_locality_marker; candidate=false; requires uk.address_locality_markers. | `м.` / `xyz.` | test_addresses.py locality composite case. |
| uk.address_building_marker_dotted / uk | Known building marker WORD + attached period. | address_building_marker; candidate=false; requires uk.address_building_markers. | `буд.` / `xyz.` | test_addresses.py building cases. |
| uk.address_unit_marker_dotted / uk | Known unit marker WORD + attached period. | address_unit_marker; candidate=false; requires uk.address_unit_markers. | `кв.` / `xyz.` | test_addresses.py apartment and office cases. |
| uk.address_postal_marker_dotted / uk | Known postal marker WORD + attached period. | address_postal_marker; candidate=false; requires uk.address_postal_markers. | `інд.` / `xyz.` | Postal marker inventory path. |
| uk.address_postal_marker_phrase / uk | Postal prefix WORD + postal marker WORD across a horizontal gap. | address_postal_marker; candidate=false; requires uk.address_postal_prefixes and uk.address_postal_markers. | `поштовий індекс` / `поштовий будинок` | test_addresses.py postal phrase case. |
| uk.address_street_name / uk | Known undotted street marker + capitalized WORD across a horizontal gap. | address_street; candidate=true; requires uk.address_street_markers. | `вулиця Зелена` / `вулиця життя` | test_addresses.py unlisted-name and prose cases. |
| uk.address_street_name_dotted / uk | Dotted street marker + capitalized WORD across a horizontal gap. | address_street; candidate=true; requires uk.address_street_markers. | `вул. Зелена` / `вул. життя` | test_addresses.py exact-boundary cases. |
| uk.address_street_name_extend / uk | Street fragment + capitalized WORD, capped at three name words. | address_street; candidate=true; requires uk.address_street_markers. | `пров. Незнайомих Вулиць` / fourth name word | test_addresses.py bounded-name case. |
| uk.address_locality_name / uk | Known undotted locality marker + capitalized WORD across a horizontal gap. | address_locality; candidate=true; requires uk.address_locality_markers. | `місто Київ` / `місто життя` | test_addresses.py composite locality case. |
| uk.address_locality_name_dotted / uk | Dotted locality marker + capitalized WORD across a horizontal gap. | address_locality; candidate=true; requires uk.address_locality_markers. | `м. Київ` / `м. життя` | test_addresses.py locality composite case. |
| uk.address_locality_name_extend / uk | Locality fragment + capitalized WORD, capped at three name words. | address_locality; candidate=true; requires uk.address_locality_markers. | `с. Нова Каховка` / fourth name word | test_addresses.py locality and boundary cases. |
| uk.address_number_slash / uk | DIGIT + tight slash + DIGIT; left width 1–6 and right width 1–3. | address_number; candidate=false. | `10/2` / `10 / 2` | test_addresses.py slash-number and provenance cases. |
| uk.address_number_suffix / uk | One-to-six-digit field + tight hyphen + one uppercase Latin/Ukrainian letter. | address_number; candidate=false. | `15-А` / `15-АБ` | test_addresses.py ambiguous house-suffix case. |
| uk.address_building / uk | Undotted building marker + bounded numeric/address-number operand. | address_building; candidate=true; requires uk.address_building_markers. | `будинок 12` / `будинок 1234567` | test_addresses.py building cases. |
| uk.address_building_dotted / uk | Dotted building marker + bounded numeric/address-number operand. | address_building; candidate=true; requires uk.address_building_markers. | `буд. 10/2` / partial `буд. 10` in `буд. 10/2` | test_addresses.py slash-number truncation case. |
| uk.address_unit / uk | Undotted unit marker + bounded numeric/address-number or existing identifier/numbered_identifier operand. | address_unit; candidate=true; requires uk.address_unit_markers. | `офіс 05`, `офіс AB-12` / `офіс 1234567` | test_addresses.py numeric and identifier office cases. |
| uk.address_unit_dotted / uk | Dotted unit marker + bounded numeric/address-number or existing identifier/numbered_identifier operand. | address_unit; candidate=true; requires uk.address_unit_markers. | `кв. 42`, `оф. AB-12` / `кв. 1234567` | test_addresses.py apartment and nested-provenance cases. |
| uk.address_postal_code / uk | Undotted postal marker + exactly five ASCII digits across a horizontal gap. | address_postal; candidate=true; requires uk.address_postal_markers. | `індекс 01001` / `індекс 0100` | test_addresses.py postal-code cases. |
| uk.address_postal_code_marked / uk | Dotted or multiword postal marker + exactly five ASCII digits. | address_postal; candidate=true; requires uk.address_postal_markers. | `поштовий індекс 01001` / `поштовий індекс 0100` | test_addresses.py postal phrase case. |
| uk.address_locality_street / uk | Locality fragment + attached comma + street fragment. | address; candidate=true. | `м. Київ, вул. Зелена` / missing locality marker | test_addresses.py full composite case. |
| uk.address_street_building / uk | Street fragment + attached comma + marked building component. | address; candidate=true. | `вул. Зелена, буд. 12` / `Зелена, буд. 12` | test_addresses.py composite cases. |
| uk.address_street_building_space / uk | Street fragment + horizontally separated marked building component. | address; candidate=true. | `вулиця Зелена будинок 12` / unmarked neighboring numbers | Address grammar and marker tests. |
| uk.address_street_number / uk | Street fragment + attached comma + bounded explicit house-number operand. | address; candidate=true. | `вул. Шевченка, 15-А` / `Зелена, 15-А` | test_addresses.py ambiguous number case. |
| uk.address_street_number_space / uk | Street fragment + horizontally separated explicit house-number operand. | address; candidate=true. | `вул. Шевченка 15` / unrelated whitespace-separated numbers | test_addresses.py marked street-number case. |
| uk.address_street_unit / uk | Street fragment + attached comma + marked unit component. | address; candidate=true. | `вул. Зелена, кв. 42` / unmarked unit number | Unit component tests. |
| uk.address_street_unit_space / uk | Street fragment + horizontally separated marked unit component. | address; candidate=true. | `вул. Зелена кв. 42` / unmarked neighboring prose | Unit component tests. |
| uk.address_extend_building / uk | Address component + attached comma + marked building component. | address; candidate=true. | `м. Київ, вул. Зелена, буд. 12` / ordinary sentence boundary | test_addresses.py nested component case. |
| uk.address_extend_building_space / uk | Address component + horizontally separated marked building component. | address; candidate=true. | `м. Київ, вул. Зелена будинок 12` / plain numeric continuation | Address grammar composite cases. |
| uk.address_extend_unit / uk | Address component + attached comma + marked unit component. | address; candidate=true. | `вул. Зелена, буд. 12, кв. 42` / unmarked number | test_addresses.py nested-provenance case. |
| uk.address_extend_postal / uk | Address component + attached comma + marked postal component. | address; candidate=true. | `м. Київ, індекс 01001` / five digits without a postal marker | Postal marker and composite tests. |
| uk.address_locality_postal / uk | Locality fragment + attached comma + marked postal component. | address; candidate=true. | `м. Київ, індекс 01001` / unmarked five digits | Postal marker and locality tests. |
| uk.address_postal_locality / uk | Marked postal component + attached comma + locality fragment. | address; candidate=true. | `індекс 01001, м. Київ` / unmarked locality | Postal and locality composition tests. |

## Structural form and dependency map

The following edges identify all form-to-form composition paths. A rule output with no outgoing edge is a terminal structure in the current catalog, not an unreachable form.

| Input/seed | Producing rules | Consuming rules |
|---|---|---|
| Atomic DIGIT anchor | common.digit_anchor | Numeric families: common.decimal, group_pair, dot_pair, dot_decimal, date_direct, range, slash_fraction, colon rules, signed_number, percent, math_binary, numbered/model/version rules; uk and opt-in en measurement/money/duration/ordinal rules. |
| Atomic email @ anchor | common.email_anchor | common.email_core; email core and email hypotheses feed local-prefix and domain-label rules. |
| Atomic uppercase identifier label | common.identifier_label_anchor | common.hyphenated_identifier, common.hyphenated_letter_identifier, common.short_model_code. |
| Atomic listed math operator | common.math_operator_anchor | common.math_binary; resulting expressions feed math_extend and math_group; math_power and colon_fields can also be math operands. |
| Unicode numeric feature anchor | common.numeric_form_anchor | Numeric rules via fraction/Roman/superscript/subscript attributes; script digits additionally compose repeated script-number and script-fraction structures, while superscript numbers feed common.math_superscript. |
| Quoted payload atom | common.quoted_literal_seed or common.quoted_literal_single | common.quoted_literal_prefix → further prefixes or common.quoted_literal_join; a single complete SYMBOL can be an atomic candidate. |
| Dotted uppercase letter | common.initials_anchor | common.initials_part → common.initials_prefix → more prefixes or common.initials_join. |
| Known Ukrainian abbreviation | uk.known_abbreviation | Atomic candidate. |
| Ukrainian uppercase consonant-only word | structural.unicode provides case; uk.letters provides uk.consonant_only; uk.uppercase_consonants | Atomic candidate when both features match. |
| Dotted Ukrainian abbreviation base | uk.dotted_abbreviation_anchor | uk.abbreviation_period; also duration path for overlap entries such as год and хв. |
| Ukrainian address marker | uk.address_marker | Dotted marker helpers and explicit street, locality, building, unit and postal compositions under uk.address_*. |
| Space-grouped number | common.group_pair | common.group_extend → further space-grouped forms; common.grouped_decimal can extend a grouped form. |
| Numeric amount, range and language lexical resources | Existing numeric forms; `common.currency_codes`; `uk`/`en` quantity units, currency words and magnitudes | Quantity and money hypotheses; explicit `%`, degree, `/`, middle-dot and `×` structures. Magnitudes may feed currency and unit composition; ranges with units retain the selected numeric-range derivation. |
| Dimension amount and multiplication sign | Numeric amount + `×` + numeric amount + known unit | `uk.quantity_dimension`, `en.quantity_dimension`; the separate numeric math expression remains available. |
| Unit rate or compound connector | Amount + known unit + `/` or middle dot + known unit | `uk.quantity_unit_rate`, `en.quantity_unit_rate`, `uk.quantity_compound_unit`, `en.quantity_compound_unit`. |
| Punctuation-grouped number | common.group_punctuated_pair | common.group_punctuated_extend requires the same separator; common.grouped_decimal accepts a distinct comma/dot decimal separator. |
| Leading-zero sequence | common.leading_zero_pair | common.leading_zero_extend and reusable numeric consumers. |
| Superscript/subscript digits | common.numeric_form_anchor | common.superscript_number/common.subscript_number compose repeated digits; common.unicode_script_fraction combines them around ⁄; superscript_number also feeds common.math_superscript. |
| Dotted or slash-separated numeric pair | common.dot_pair, common.slash_pair | Calendar routes and common.numeric_field_sequence consume the selected pair. Decimal and fraction derivations can coexist on the pair interval. |
| Decimal / grouped / leading-zero / fraction / script-number / signed / range | Corresponding common numeric rules | Numeric operands for percent, math, range, and Ukrainian/English measurements; only measurement amounts admit numeric_range. Decimal and grouped alternatives are retained where punctuation supports both structures. |
| Colon fields | common.colon_pair, common.colon_triple | common.colon_range, common.math_binary and common.math_extend. |
| Email core | common.email_core (noncandidate) or recursive common.email_local_prefix_core | common.email_domain_label, common.email_local_prefix_core. |
| Domain label and host | common.domain_label_* and common.domain_host | Right-to-left domain extension, email hosts, bare domains, and URL authorities. |
| Email local part | common.email_local_join and common.email_local_punctuated | Core, full dotted host, or bracketed IP email paths. |
| IP field and address | common.ip_hex_field, common.ipv6_* and common.ipv4 | Continued IPv6 fields, bracketed hosts, prefix lengths, ports, and URL authorities. |
| URL scheme, authority, and tails | common.url_* | Scheme feeds authority. Authority and bare domain feed path/query/fragment, with independent transitions for parameters. |
| File root and path | common.file_root_* and common.file_path_* | Tight path continuation with balanced delimiters. |
| Social marker body | common.handle_* and common.hashtag_* | Tight body continuation. |
| Alternating identifier fragment | common.identifier_digit_label / common.identifier_fragment_extend | The fragment extends without projecting a candidate. A short uppercase label can complete it tightly or across an allowed connector. |
| Numbered identifier | common.numbered_identifier | common.numbered_identifier_extend. |
| Version prefix / dotted version | common.version_prefix and common.dotted_version_prefix / common.version_field | common.version_field permits repeated dotted fields. |
| Quoted-literal prefix | common.quoted_literal_prefix (noncandidate) | Further prefixes and common.quoted_literal_join. |
| Dotted initial / initials prefix | common.initials_part / common.initials_prefix (noncandidates) | common.initials_prefix and common.initials_join. |
| Duration part / duration | uk.duration_unit, uk.dotted_duration_unit, uk.duration_extend | uk.duration_extend and uk.duration_range. |

The current terminal forms include numeric_date, colon_range, numeric_range, identifier, email, measurement, money, address, address_street, address_locality, address_building, address_unit, address_postal, math_expression, math_group, math_power, numbered_identifier, dotted_version, quoted_literal, initials, abbreviation, ordinal_suffix, duration and duration_range. This is expected for candidate-producing endpoints. Intermediate forms with no current consumer are not evident in the inspected catalog.

The graph engine additionally requires every composition to be contiguous, anchor-reachable, within hard/protected boundaries, and based on composable selected hypotheses. Secondary-only composition is allowed. These runtime constraints are not repeated in individual rule rows.

## Existing test coverage map

Catalog assertions are concentrated in test_catalog.py; atomic features, Unicode, resources, language presets and registry dependencies are in test_atomic_runtime.py. The audit added a rule-ID inventory consistency check and ran the Span Detection test suite.

| Coverage group | Existing evidence |
|---|---|
| Catalog inventory completeness | test_rule_catalog_audit_lists_every_registered_builtin_rule compares documented anchor and composition IDs with the built-in registry; it does not assert rule behavior. |
| Atomic Unicode features and exact source slices | test_unicode_tokens_features_and_exact_source; test_randomized_source_intervals_and_graph_invariants. |
| Feature/resource registry behavior and English opt-in | test_feature_resources_and_ownership; test_en_feature_and_rule_presets_are_opt_in. The latter exercises English measurement only. |
| Common numeric, dates, ranges, unit/currency surfaces, identifiers and email | test_catalog_example_in_context; test_overlap_and_alternative_date_provenance; test_measurement_uses_selected_numeric_range; test_letter_identifier_uses_secondary_anchors. Some cases assert output surface only and do not pin a rule ID. |
| Named numeric, math, identifier and Ukrainian suffix ports | 21 parameter cases in test_ported_rule_creates_exact_candidate assert the expected rule ID for slash/mixed fractions, signed numbers, colon structures, decimal, percent, math, numbered/model/version forms, dotted durations, duration extension/range, ordinal suffix and abbreviation. |
| Quoted literals and initials | Positive/negative families assert boundaries, selected provenance, Unicode graphemes, full initials, adjacency and hard/protected boundaries. |
| Negative and protection behavior | test_new_catalog_rules_reject_near_misses, test_ported_rules_reject_invalid_compositions, test_negative_cases_and_explicit_protection, and test_protected_japanese_span_preserves_atoms_and_blocks_numeric_anchor. |
| Candidate provenance and aggregation | Date alternatives, selected range derivations, secondary-only identifier composition, dotted decimal alternatives, graph tests and candidate projections. No dedicated catalog-wide rule/flag matrix exists. |
| Missing direct coverage | No direct test for en.money; no test isolates uk.uppercase_consonants; no test pins direct common.numbered_identifier, common.email_core/each email extension, or most terminal flags; common.surface outputs and several structural feature outputs have no built-in rule consumer. The new inventory check guards ID completeness only; existing broad-output tests do not prove each registration's behavior independently. |

## DEV residual error comparison

The original audit snapshot below was evaluated against the approved UKTN DEV v1.0 configuration before RE-06. The saved quote/initials ablation in experiments/span-detection/uktn-dev-v1.0-quoted-initials-ablation.json has that same snapshot's results. This is engineering evidence on DEV, not held-out evidence; the paired RE-06 result is recorded after the table.

| Method | Candidates | TP | FP | FN | Exact-boundary precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Span Detection v1 | 21,060 | 2,951 | 18,109 | 1,342 | 14.01% | 68.74% | 23.28% |
| Span Detection v2 | 11,017 | 2,634 | 8,383 | 1,659 | 23.91% | 61.36% | 34.41% |

Both methods returned SUCCESS for all 3,076 records. Paired exact-interval outcomes: 2,271 both hit, 979 both miss, 680 v1-only and 363 v2-only. Of v2's 1,659 misses, 493 had no overlapping candidate and 1,166 had at least one overlapping but inexact candidate.

| Reference class | Exact hits / references | Recall | Catalog-related residual pattern |
|---|---:|---:|---|
| ABBREVIATION | 79 / 192 | 41.1% | Finite 8-entry standalone list and 19-entry dotted list; multiword and absent forms such as доц. are uncovered. |
| ADDRESS | 22 / 188 | 11.7% | No street/address grammar. Dotted abbreviation rules detect вул. but do not attach a following street, building or office number. |
| CARDINAL | 219 / 227 | 96.5% | Strong numeric coverage; textual ranges such as 10 до 15 and some identifier-like digit forms have no path. |
| DATE | 125 / 185 | 67.6% | Numeric dotted dates are supported; month-name forms such as 1 грудня and numeric-plus-year-word forms such as 2025 році are not. |
| DECIMAL | 180 / 193 | 93.3% | In the pre-RE-06 snapshot, locale mixtures such as 12,345.06 and leading separator forms such as .5 remain gaps. |
| DIGIT | 122 / 128 | 95.3% | Atomic digit runs are candidates; structured identifiers such as 00‑42 (U+2011) and separated code forms need paths not in the current dash set. |
| DURATION | 196 / 223 | 87.9% | Resource-backed units work; missing inflections such as днями and four-field clock durations exceed current patterns. |
| ELECTRONIC | 26 / 305 | 8.5% | Only email structures exist. No URL, IP, social handle, file path, timezone or general electronic-address catalog is present. |
| FRACTION | 202 / 209 | 96.7% | In the pre-RE-06 snapshot, vulgar glyph and slash fractions work; superscript/subscript fraction spellings such as ³⁄₄ lack a path. |
| IDENTIFIER | 195 / 427 | 45.7% | ASCII uppercase hyphenated labels, N/№ prefixes and v4.2.7 patterns are covered; v.1.2.3, underscore and broader alphanumeric identifiers are not. |
| LETTERS | 133 / 272 | 48.9% | Dotted initials improved; standalone Latin labels such as API and single letter A have no default candidate anchor. |
| MATH | 186 / 361 | 51.5% | In the pre-RE-06 snapshot, binary expressions, groups and superscripts exist; unary/operator nesting, implicit scientific notation and slash-division interpretation are incomplete. |
| MEASURE | 140 / 265 | 52.8% | A number/range plus one exact unit word works; compound measures such as 20 × 30 см and symbol-based units such as 50°27′ are not composed. |
| MONEY | 113 / 249 | 45.4% | Numeric amount plus one exact currency word works; magnitude words such as млрд, amount ranges and currency symbols lack paths. |
| ORDINAL | 143 / 156 | 91.7% | Numeric-hyphen-suffix patterns work for listed suffixes; suffix/resource omissions and textual ordinals remain. |
| TELEPHONE | 90 / 172 | 52.3% | Digits and some signs compose generically, but there is no telephone grammar for country/area groups, extensions, or tel: prefixes. |
| TIME | 147 / 169 | 87.0% | Two/three colon fields and ranges are covered; ISO T prefixes, negative-looking clock forms and four-field times remain. |
| VERBATIM | 316 / 372 | 84.9% | Quote-context symbols/emoji improved; unquoted standalone * / # and quoted single-token digit payloads still lack a complete-span route. |

Representative exact misses from the evaluator include вул. Садова (only вул. is proposed), 10 до 15 (only the numbers), 1 грудня (only 1), .5 (only 5), 00‑42 (only the digit runs), 3 днями (only 3), https://example.com/a_(b) (no candidate), v.1.2.3 (only the version digits), 50°27′ (only numeric subspans), 2,4 млрд грн (only 2,4), 1,25e−3 (separate decimal and exponent-like candidates), 20 × 30 см (partial measure), and a tel: value (partial phone groups).

### RE-06 paired DEV comparison

The numeric-rule implementation was compared per record against the immediately preceding revision using the same default UKTN DEV v1.0 configuration. Each run completed all 3,076 records; the detector received only `original_text`. The approved DEV JSONL SHA-256 is `75fb9f8093de880863380f0a5f4bd4d578cce568cff607ff3eec873dd4c7bbb9`; the exact command and environment are recorded in [VR-20261209-12](../../../../project/tts-frontend/management/VERIFICATION.md#фундаментальні-числові-правила-span-detection-v2).

| v2 exact-boundary metric | Before | RE-06 | Change |
|---|---:|---:|---:|
| Candidates | 11,017 | 11,283 | +266 |
| TP | 2,634 | 2,682 | +48 |
| FP | 8,383 | 8,601 | +218 |
| FN | 1,659 | 1,611 | −48 |
| Precision | 23.91% | 23.77% | −0.14 pp |
| Recall | 61.36% | 62.47% | +1.12 pp |
| F1 | 34.41% | 34.44% | +0.03 pp |

The saved-report comparison contained per-record spans: **48 newly recovered exact intervals, zero lost exact intervals, 218 new false-positive intervals, and zero removed false positives**. Newly recovered references were CARDINAL 4, DECIMAL 10, DIGIT 5, FRACTION 1, IDENTIFIER 2, MATH 1, MEASURE 2, MONEY 1, ADDRESS 1, ELECTRONIC 2, and TELEPHONE 19. The broader numeric structures also formed candidate substrings in other annotated records; these additions modestly lowered precision while increasing recall. Rule provenance is descriptive, not a causal ablation result.

| Reference class | Before exact recall | RE-06 exact recall |
|---|---:|---:|
| ABBREVIATION | 79/192 (41.1%) | 79/192 (41.1%) |
| ADDRESS | 22/188 (11.7%) | 23/188 (12.2%) |
| CARDINAL | 219/227 (96.5%) | 223/227 (98.2%) |
| DATE | 125/185 (67.6%) | 125/185 (67.6%) |
| DECIMAL | 180/193 (93.3%) | 190/193 (98.4%) |
| DIGIT | 122/128 (95.3%) | 127/128 (99.2%) |
| DURATION | 196/223 (87.9%) | 196/223 (87.9%) |
| ELECTRONIC | 26/305 (8.5%) | 28/305 (9.2%) |
| FRACTION | 202/209 (96.7%) | 203/209 (97.1%) |
| IDENTIFIER | 195/427 (45.7%) | 197/427 (46.1%) |
| LETTERS | 133/272 (48.9%) | 133/272 (48.9%) |
| MATH | 186/361 (51.5%) | 187/361 (51.8%) |
| MEASURE | 140/265 (52.8%) | 142/265 (53.6%) |
| MONEY | 113/249 (45.4%) | 114/249 (45.8%) |
| ORDINAL | 143/156 (91.7%) | 143/156 (91.7%) |
| TELEPHONE | 90/172 (52.3%) | 109/172 (63.4%) |
| TIME | 147/169 (87.0%) | 147/169 (87.0%) |
| VERBATIM | 316/372 (84.9%) | 316/372 (84.9%) |

The 90 negative-control records had **zero candidates before and after and no changed record outputs**. Candidate density changed from 7.29 to 7.46 candidates per 100 characters, 29.58 to 30.29 per 100 tokens, and 3.58 to 3.67 per record.

| Full DEV graph/agenda statistic | Before | RE-06 | Change |
|---|---:|---:|---:|
| Graph nodes | 42,583 | 42,814 | +231 |
| Derivations | 5,969 | 6,741 | +772 |
| Composition attempts | 8,008 | 10,126 | +2,118 |
| Successful compositions | 5,973 | 6,746 | +773 |
| Agenda steps | 15,315 | 16,103 | +788 |
| Skipped attempts | 7,273 | 8,285 | +1,012 |
| Stale agenda items | 632 | 1,172 | +540 |
| Maximum depth / span / agenda | 7 / 13 / 29 | 7 / 13 / 29 | unchanged |

Maximums above are depth, token span and per-record agenda peak. Runtime profiling was not enabled; deterministic counts are separate from wall-clock performance. Full JSON reports and comparison were saved to `/private/tmp/uktn-dev-re06-before.json`, `/private/tmp/uktn-dev-re06-final.json` and `/private/tmp/uktn-dev-re06-final-comparison.json`.

The ablation added 353 exact matches relative to the immediately preceding v2 revision: 318 from quoted literals and 35 from initials; it lost no prior exact matches. The run reports no new candidates on the 90 no-reference records. It did add one false positive inside a positive record, uktn-dev-verbatim-0063, because the adjacent quoted payload ««» selects the inner opener while the reference selects the first opener. Full results are in the linked ablation artifact.

### RE-11 paired DEV update

The baseline was the immediately preceding clean RE-10 revision. The common and Ukrainian quantity rules added **126 exact matches and lost none** on the same DEV v1.0 configuration. TP/FP/FN changed 3,046/8,709/1,247 → 3,172/8,826/1,121; exact-boundary P/R/F1 changed 25.91/70.95/37.96% → 26.44/73.89/38.94%. MEASURE recall rose 142/265 → 183/265 and MONEY recall 114/249 → 199/249; all other reference classes were unchanged. The rules added 117 FP and 243 candidates. No candidates were introduced on the 90 negative-control records. Graph nodes increased by 243, derivations by 827 and successful compositions by 827; maximum depth, token span and agenda peak did not change. The subfamily ablation table and full verification evidence are in [VR-20261209-17](../../../../project/tts-frontend/management/VERIFICATION.md#структури-кількості-span-detection-v2).

### RE-14 paired DEV update

The baseline was the immediately preceding clean revision (`1d2c978`), evaluated with the same UKTN DEV v1.0 release, detector configuration and full per-record protocol. Address rules recovered **89 exact ADDRESS spans and lost none**. ADDRESS recall rose from 23/188 (12.2%) to 112/188 (59.6%); every other reference class was unchanged. TP/FP/FN changed 3,197/8,882/1,096 → 3,286/9,166/1,007, with exact-boundary P/R/F1 26.47/74.47/39.05% → 26.39/76.54/39.25%. The family added 284 FP and 373 candidates. Candidate density grew by 0.12 per record, 0.25 per 100 characters and 1.00 per 100 tokens. The `addresses` family ablation removed the same 89 exact matches and 373 candidates, confirming the marginal result.

Two of the 90 no-reference controls gained three address-fragment candidates: `вулиці Зеленій` in `uktn-dev-abbr-0114`, and `вулиця Садова` plus `місто Київ` in `uktn-dev-address-0105`. They are explicit marker/name fragments; downstream classification must decide whether those mentions are addresses. Graph nodes rose 45,128 → 45,590 (+462), derivations 11,220 → 12,253 (+1,033), composition attempts 33,046 → 34,495 (+1,449), and agenda steps 22,157 → 23,373 (+1,216). Maximum depth, token span and agenda peak remained 13, 18 and 38. Full paired metrics and evidence are in [VR-20261209-19](../../../../project/tts-frontend/management/VERIFICATION.md#адресні-структури-span-detection-v2).

## Findings and priorities

### P0 — Structural family coverage limits

The original audit identified gaps in electronic entities, addresses and telephone-like sequences. RE-09 added major electronic subfamilies. RE-10 added bounded digit grouping, extensions and telephone URI composition. RE-14 adds bounded Ukrainian address fragments; assignment validation, national address ordering and wider postal-code formats remain outside the structural rules. [Telephone-like structure policies](TELEPHONE-STRUCTURES.md) · [Address structure policies](ADDRESS-STRUCTURES.md)

### P0 — Slash division loses a structural alternative (resolved by RE-06)

`common.slash_fraction` still represents tight and spaced slash forms. `_explicit_division` now also allows `common.math_binary` for spaced digit/slash/digit, so `12 / 3` keeps both structural hypotheses; tight `12/3` remains fraction-only. Paired tests pin both outcomes.

### P1 — Quoted one-token digit payloads are unreachable

Ordinary digits are not admitted by the literal grapheme pattern: it accepts punctuation/symbol graphemes and keycap digits. Even for a recognized digit piece, a contiguous number is one DIGIT atom, while common.quoted_literal_single accepts SYMBOL only and common.quoted_literal_join needs two operands (a seed/prefix plus another literal piece). Thus a quoted number such as «42» has only the inner numeric candidate, not the payload interval. The existing negative quote test explicitly exercises «42», but currently treats it as no quoted-literal candidate. Review whether ordinary numeric payloads belong in the verbatim catalog; preserve the no-direct-detection composition architecture if so.

### P1 — Lexical attachments and condition asymmetry

Measurements allow numeric_range; money rules do not. Money resources only contain short exact currency words, so 2,4 млрд грн, amounts with magnitudes, and currency symbols have no attachment path. Unit forms and case behavior differ by resource; finite lexicons miss inflections (for example днями). These conditions explain many MEASURE, MONEY and DURATION misses. Rule-specific resource expansion or form changes need synthetic positive/negative cases because a broader matcher also grows false positives.

**RE-11 update:** magnitude, currency symbol/code, percent, temperature, unit-rate, compound-unit, dimension and shared-unit range compositions are now registered as separate structural hypotheses. Language lexicons hold the inflected unit and currency words; common composition logic consumes them. The finite vocabularies still leave uncovered inflections, symbols, codes and regional notations. See [quantity structure policies](QUANTITY-STRUCTURES.md) and the paired DEV record below.

### P1 — Date, identifier, math and numeric composition gaps

RE-08 extends numeric date-shaped sequences and compact identifiers. Textual month attachments, ordinary lowercase identifiers and broader connector grammars remain open. Math coverage still centers on explicit operators, simple bracket groups and superscripts. See the paired DEV record for exact coverage and the resulting cross-family false positives. [RE-08 verification](../../../../project/tts-frontend/management/VERIFICATION.md#алфавітно-цифрові-структури-span-detection-v2)

### P1 — Dotted-number candidates and alternate hypotheses

`common.dot_pair`, candidate `common.dot_decimal`, noncandidate `common.dot_decimal_hypothesis`, and the three date rules share dotted numeric boundaries. Adjacent fields retain a decimal derivation without promoting every component of a date/version-like run into a candidate. This keeps a decimal structure available to downstream composition while retaining the candidate policy. Tests cover date alternatives and adjacent dotted pairs; a broader matrix across protected/hard boundaries remains useful.

### P1 — Candidate is an aggregate flag, not a final structural filter

CandidateExtractor returns each node whose aggregate is_candidate is true. For composite nodes, the graph ORs candidate/composable flags across derivations. The 50 helper rules marked noncandidate remain composable and can be consumed; if the same interval has another candidate derivation, the node is still projected. There is no v2 post-composition incomplete-right-boundary or terminal-punctuation filter. The v1 experiment description documents such suppression for its own detector and must not be read as v2 behavior. This is consistent with rule-controlled candidate flags, but catalog authors must account for every candidate derivation on shared intervals.

### P2 — Unconsumed feature outputs and test gaps

The built-in catalog has no rule consumer for common.surface features, structural keys unicode_categories, ascii_digits and fullwidth_digits, uk.has_vowels, or English vowel features. These remain visible token features and may be intended for downstream consumers; they are not evidence of unreachable graph forms. More directly, en.money has no direct test, uk.uppercase_consonants is not isolated by a test, and several intermediate candidate/composable flags are only indirectly exercised. A generated catalog-to-test inventory would make future additions less likely to leave conditions and flags unverified.

## Design-conformance observations

* No direct candidate detector bypassing the Composition Engine was found. All built-in composite candidates are registered CompositionRule instances; regular expressions are used within token/operand conditions and guards.
* All inspected code paths operate on original source slices and offsets; Unicode features do not rewrite source text.
* Anchor matching remains atomic. Compositions preserve selected derivations, and the runtime enforces contiguity, anchor reachability, protected ranges and hard boundaries.
* Structural detection remains independent of final semiotic class. DEV reference classes are used only after detection to group recall.
* Spaced slash expressions retain both fraction and division derivations; tight slash fractions retain the fraction-only policy.
* Dotted runs retain noncandidate decimal derivations in addition to dot-pair and date paths, while the candidate boundary guard avoids promoting each component of a date/version-like run.
* The prior Span Detection v1 implementation was inspected as an evaluation baseline and was not modified.

For electronic policies and RE-09 results, see [Electronic structures](ELECTRONIC-STRUCTURES.md).

## Audit limitations

The original audit was static plus its approved DEV comparison. RE-06 adds focused synthetic behavior checks, the full Span Detection pytest suite, per-record paired DEV comparison, and deterministic graph/agenda statistics through the RE-05 evaluator. No Validation or independent TEST data was used.
