"""Typed structural-form identifiers, built-in metadata, and reusable predicates."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any

from .contracts import NodeType


class StructuralFormId(str, Enum):
    ADDRESS = "address"
    ADDRESS_BUILDING = "address_building"
    ADDRESS_BUILDING_MARKER = "address_building_marker"
    ADDRESS_LOCALITY = "address_locality"
    ADDRESS_LOCALITY_MARKER = "address_locality_marker"
    ADDRESS_NUMBER = "address_number"
    ADDRESS_POSTAL = "address_postal"
    ADDRESS_POSTAL_MARKER = "address_postal_marker"
    ADDRESS_STREET = "address_street"
    ADDRESS_STREET_MARKER = "address_street_marker"
    ADDRESS_UNIT = "address_unit"
    ADDRESS_UNIT_MARKER = "address_unit_marker"
    ABBREVIATION = "abbreviation"
    COLON_FIELDS = "colon_fields"
    COLON_RANGE = "colon_range"
    DECIMAL = "decimal"
    DOT_PAIR = "dot_pair"
    DOTTED_INITIAL = "dotted_initial"
    DOTTED_VERSION = "dotted_version"
    DOMAIN_HOST = "domain_host"
    DOMAIN_LABEL = "domain_label"
    DOMAIN_NAME = "domain_name"
    DURATION = "duration"
    DURATION_PART = "duration_part"
    DURATION_RANGE = "duration_range"
    DIMENSION = "dimension"
    EMAIL = "email"
    EMAIL_CORE = "email_core"
    EMAIL_LOCAL_PART = "email_local_part"
    FILE_PATH = "file_path"
    FILE_PATH_ROOT = "file_path_root"
    GROUPED = "grouped"
    HASHTAG = "hashtag"
    HEX_FIELD = "hex_field"
    IDENTIFIER = "identifier"
    IDENTIFIER_FRAGMENT = "identifier_fragment"
    INITIALS = "initials"
    INITIALS_PREFIX = "initials_prefix"
    IP_BRACKETED = "ip_bracketed"
    IP_ENDPOINT = "ip_endpoint"
    IP_PREFIX = "ip_prefix"
    IPV4 = "ipv4"
    IPV6 = "ipv6"
    IPV6_SEQUENCE = "ipv6_sequence"
    LEADING_ZERO_SEQUENCE = "leading_zero_sequence"
    MATH_EXPRESSION = "math_expression"
    MATH_GROUP = "math_group"
    MATH_POWER = "math_power"
    MAGNITUDE = "magnitude"
    MEASUREMENT = "measurement"
    MIXED_FRACTION = "mixed_fraction"
    MONEY = "money"
    NUMBERED_IDENTIFIER = "numbered_identifier"
    NUMERIC_DATE = "numeric_date"
    NUMERIC_FIELD_SEQUENCE = "numeric_field_sequence"
    NUMERIC_RANGE = "numeric_range"
    ORDINAL_SUFFIX = "ordinal_suffix"
    QUOTED_LITERAL = "quoted_literal"
    QUOTED_LITERAL_PREFIX = "quoted_literal_prefix"
    QUANTITY = "quantity"
    QUANTITY_RANGE = "quantity_range"
    SIGNED_NUMBER = "signed_number"
    SLASH_FRACTION = "slash_fraction"
    SLASH_PAIR = "slash_pair"
    SOCIAL_HANDLE = "social_handle"
    SUBSCRIPT_NUMBER = "subscript_number"
    SUPERSCRIPT_NUMBER = "superscript_number"
    TELEPHONE_AREA = "telephone_area"
    TELEPHONE_EXTENSION = "telephone_extension"
    TELEPHONE_GROUPS = "telephone_groups"
    TELEPHONE_URI = "telephone_uri"
    TEMPERATURE = "temperature"
    UNIT_COMPOUND = "unit_compound"
    UNIT_RATE = "unit_rate"
    URL_AUTHORITY = "url_authority"
    URL_FRAGMENT = "url_fragment"
    URL_PATH = "url_path"
    URL_QUERY = "url_query"
    URL_SCHEME = "url_scheme"
    DATE_RANGE = "date_range"
    ISO_TIME = "iso_time"
    ISO_DATETIME = "iso_datetime"
    LEXICAL_DATE = "lexical_date"
    TIMEZONE = "timezone"
    UTC_OFFSET = "utc_offset"
    YEAR_EXPRESSION = "year_expression"
    ZONED_TIME = "zoned_time"
    VERSION_PREFIX = "version_prefix"


def structural_form_id(value: StructuralFormId | str) -> str:
    """Return the serialized form value while accepting typed or custom IDs."""
    if isinstance(value, Enum):
        value = value.value
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A structural form ID must be a nonempty string.")
    return value


@dataclass(frozen=True, slots=True)
class StructuralFormSpec:
    id: str
    description: str
    required_attributes: frozenset[str] = frozenset({"form"})
    optional_attributes: frozenset[str] = frozenset()
    operand_relationships: tuple[str, ...] = ()
    produced_as_candidate: bool = True
    produced_as_intermediate: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", structural_form_id(self.id))
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("A structural form requires a description.")
        required = frozenset(self.required_attributes)
        optional = frozenset(self.optional_attributes)
        if "form" not in required:
            raise ValueError("The 'form' attribute is required for every structural form.")
        if required & optional:
            raise ValueError("Required and optional structural attributes must be disjoint.")
        if any(not isinstance(name, str) or not name for name in required | optional):
            raise ValueError("Structural attribute names must be nonempty strings.")
        relationships = tuple(self.operand_relationships)
        if any(not isinstance(item, str) or not item.strip() for item in relationships):
            raise ValueError("Operand relationships must be nonempty descriptions.")
        if (
            type(self.produced_as_candidate) is not bool
            or type(self.produced_as_intermediate) is not bool
        ):
            raise ValueError("Structural form usage flags must be bool.")
        object.__setattr__(self, "required_attributes", required)
        object.__setattr__(self, "optional_attributes", optional)
        object.__setattr__(self, "operand_relationships", relationships)


class StructuralFormRegistry:
    """A local, extensible catalog of structural-form metadata."""

    def __init__(self, forms: Iterable[StructuralFormSpec] = ()) -> None:
        self._forms: dict[str, StructuralFormSpec] = {}
        for form in forms:
            self.register(form)

    def register(self, form: StructuralFormSpec, *, override: bool = False) -> None:
        if not isinstance(form, StructuralFormSpec):
            raise TypeError("Expected StructuralFormSpec.")
        if type(override) is not bool:
            raise TypeError("override must be bool.")
        if form.id in self._forms and not override:
            raise ValueError(f"Duplicate structural form ID {form.id!r}.")
        self._forms[form.id] = form

    def get(self, form_id: StructuralFormId | str) -> StructuralFormSpec:
        return self._forms[structural_form_id(form_id)]

    def contains(self, form_id: StructuralFormId | str) -> bool:
        return structural_form_id(form_id) in self._forms

    def snapshot(self) -> Mapping[str, StructuralFormSpec]:
        return MappingProxyType(self._forms.copy())

    def __len__(self) -> int:
        return len(self._forms)


_F = StructuralFormId

BUILTIN_STRUCTURAL_FORM_SPECS = (
    StructuralFormSpec(
        _F.ADDRESS,
        "A bounded address fragment composed from marked locality, street, building, unit, or postal components.",
        operand_relationships=(
            "locality + comma + street",
            "street + optional comma + marked building or explicit house number",
            "address + comma + marked unit or postal code",
        ),
    ),
    StructuralFormSpec(
        _F.ADDRESS_BUILDING,
        "A building marker followed by a structurally bounded building number.",
        operand_relationships=("building marker + numeric or address-number form",),
    ),
    StructuralFormSpec(
        _F.ADDRESS_BUILDING_MARKER,
        "A language-specific building or building-section marker.",
        operand_relationships=("known WORD, optionally followed by an attached period",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.ADDRESS_LOCALITY,
        "A locality marker and a bounded one-to-three-word locality name fragment.",
        operand_relationships=("locality marker + one to three capitalized WORDs",),
    ),
    StructuralFormSpec(
        _F.ADDRESS_LOCALITY_MARKER,
        "A language-specific city, settlement, or locality marker.",
        operand_relationships=("known WORD, optionally followed by an attached period",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.ADDRESS_NUMBER,
        "A tightly written slash or letter suffix attached to a house number.",
        operand_relationships=(
            "short DIGIT field + slash + short DIGIT field",
            "DIGIT field + hyphen + uppercase letter",
        ),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.ADDRESS_POSTAL,
        "A postal marker and five-digit postal-code field.",
        operand_relationships=("postal marker + five DIGITs",),
    ),
    StructuralFormSpec(
        _F.ADDRESS_POSTAL_MARKER,
        "A language-specific postal-code marker, optionally using a marked phrase.",
        operand_relationships=("known WORD or known postal phrase",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.ADDRESS_STREET,
        "A street-type marker and a bounded one-to-three-word street name fragment.",
        operand_relationships=("street marker + one to three capitalized WORDs",),
    ),
    StructuralFormSpec(
        _F.ADDRESS_STREET_MARKER,
        "A language-specific street-type marker.",
        operand_relationships=("known WORD, optionally followed by an attached period",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.ADDRESS_UNIT,
        "An apartment, office, or room marker followed by a bounded unit identifier.",
        operand_relationships=(
            "unit marker + numeric or address-number form",
            "unit marker + existing identifier or numbered_identifier form",
        ),
    ),
    StructuralFormSpec(
        _F.ADDRESS_UNIT_MARKER,
        "A language-specific apartment, office, or room marker.",
        operand_relationships=("known WORD, optionally followed by an attached period",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.ABBREVIATION,
        "A known language-specific abbreviation attached to a period.",
        operand_relationships=("known WORD + period",),
    ),
    StructuralFormSpec(
        _F.COLON_FIELDS,
        "Two, three or four numeric fields joined by colons.",
        operand_relationships=(
            "numeric field + ':' + numeric field",
            "field + ':' + field + ':' + field",
            "tight three-field colon sequence + colon + short numeric field",
        ),
    ),
    StructuralFormSpec(
        _F.COLON_RANGE,
        "Two colon-field or ISO-like time structures joined by a range dash.",
        operand_relationships=("colon fields or ISO-like time + range dash + compatible endpoint",),
    ),
    StructuralFormSpec(
        _F.DECIMAL,
        "Digit fields joined by an accepted decimal separator, optionally with a differently separated grouped integer part.",
        operand_relationships=(
            "DIGIT + comma/dot + DIGIT",
            "grouped + distinct comma/dot decimal separator + DIGIT",
            "leading dot/comma + DIGIT",
        ),
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.DOT_PAIR,
        "A digit field, dot, and digit field retained as a composable helper.",
        operand_relationships=("DIGIT + dot + DIGIT",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.DOTTED_INITIAL,
        "A single uppercase initial with a following period.",
        operand_relationships=("uppercase letter + period",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.DOTTED_VERSION,
        "A version prefix extended by a dot and another digit field.",
        operand_relationships=("version_prefix/dotted_version + dot + DIGIT",),
    ),
    StructuralFormSpec(
        _F.DOMAIN_HOST,
        "A dotted host available to electronic consumers.",
        operand_relationships=("domain label + dot + suffix or domain_host",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.DOMAIN_LABEL,
        "A tight run of letters and digits with internal hyphens.",
        operand_relationships=("domain atom/label + optional hyphens + domain atom",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.DOMAIN_NAME,
        "A standalone dotted host with a recognized suffix.",
        operand_relationships=("domain label + dot + suffix or domain_host",),
    ),
    StructuralFormSpec(
        _F.DIMENSION,
        "Two numeric fields joined by the multiplication sign and followed by a known unit.",
        operand_relationships=("numeric amount + × + numeric amount + known language unit",),
    ),
    StructuralFormSpec(
        _F.DURATION,
        "One or more ordered numeric duration parts.",
        required_attributes=frozenset({"form", "last_unit_rank"}),
        operand_relationships=("duration + duration_part in descending unit rank",),
    ),
    StructuralFormSpec(
        _F.DURATION_PART,
        "A numeric amount attached to a known Ukrainian duration unit.",
        required_attributes=frozenset({"form", "last_unit_rank"}),
        operand_relationships=(
            "numeric amount + known duration unit",
            "numeric amount + dotted duration unit",
        ),
    ),
    StructuralFormSpec(
        _F.DURATION_RANGE,
        "Two duration structures joined by a range dash.",
        operand_relationships=("duration + range dash + duration",),
    ),
    StructuralFormSpec(
        _F.EMAIL,
        "An email-like structure with an alphabetic domain suffix.",
        operand_relationships=(
            "email_core/email + dot + alphabetic suffix",
            "email label + dot + email",
        ),
    ),
    StructuralFormSpec(
        _F.EMAIL_CORE,
        "A local-label and domain-label pair around an at sign, used as an intermediate.",
        operand_relationships=("email label + '@' + email label", "email label + dot + email_core"),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.EMAIL_LOCAL_PART,
        "A tight email local fragment immediately before an at sign.",
        operand_relationships=("text atom + optional local punctuation + atom/local part",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.FILE_PATH,
        "A rooted file path with tightly composed text and separators.",
        required_attributes=frozenset({"form", "closers"}),
        operand_relationships=("root/slash/path + attached file path atom",),
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.FILE_PATH_ROOT,
        "A relative, home, drive, UNC, or file URI path marker.",
        operand_relationships=("path marker + attached separator",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.GROUPED,
        "A leading one-to-three digit field followed by repeated three-digit groups.",
        optional_attributes=frozenset({"grouping_separator"}),
        operand_relationships=(
            "1–3 DIGIT + gap + 3 DIGIT",
            "grouped + gap + 3 DIGIT",
            "1–3 DIGIT + punctuation + 3 DIGIT",
            "grouped + same punctuation + 3 DIGIT",
        ),
    ),
    StructuralFormSpec(
        _F.HASHTAG,
        "A hash marker followed by an attached tag body.",
        operand_relationships=("hash + text/emoji atom", "hashtag + attached tag atom"),
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.SOCIAL_HANDLE,
        "An at sign followed by attached handle text, optionally containing dotted fields.",
        operand_relationships=("at sign + label", "handle + attached atom or dot and field"),
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.HEX_FIELD,
        "A hexadecimal field assembled from adjacent hex atoms.",
        operand_relationships=("hex atom or field + hex atom, at most four characters",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.IPV4,
        "Four tightly dotted decimal octets.",
        operand_relationships=("dot_pair + dot + dot_pair",),
    ),
    StructuralFormSpec(
        _F.IPV6_SEQUENCE,
        "Tight hextet fields and optional double colon.",
        operand_relationships=("hex fields, colons, or a terminal IPv4 field",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.IPV6,
        "A complete IPv6 structure with an optional compressed field run.",
        operand_relationships=("IPv6 field sequence completed by a field or compression",),
    ),
    StructuralFormSpec(
        _F.IP_BRACKETED,
        "An IP address between square brackets.",
        operand_relationships=("'[' + IPv4/IPv6 + ']'",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.IP_ENDPOINT,
        "An IPv4 address or bracketed IP address with a port field.",
        operand_relationships=("IPv4/bracketed IP + colon + port",),
    ),
    StructuralFormSpec(
        _F.IP_PREFIX,
        "An IP address with a slash and a prefix length.",
        operand_relationships=("IPv4/IPv6 + slash + prefix length",),
    ),
    StructuralFormSpec(
        _F.IDENTIFIER,
        "A compact combination of uppercase labels and digit fields, optionally joined by connectors.",
        operand_relationships=(
            "uppercase label + optionally hyphen/underscore + DIGIT",
            "uppercase label + optionally hyphen/underscore + identifier_fragment",
            "uppercase label + hyphen + DIGIT + hyphen + uppercase label",
            "ASCII uppercase label + hyphen + ASCII uppercase label",
        ),
    ),
    StructuralFormSpec(
        _F.IDENTIFIER_FRAGMENT,
        "An attached alternating run beginning with a digit field and a code label.",
        operand_relationships=(
            "DIGIT + adjacent uppercase Latin/Cyrillic label",
            "identifier_fragment + next alternating digit field or code label",
        ),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.INITIALS,
        "A complete run of two or more dotted initials.",
        operand_relationships=("initials prefix + final dotted initial",),
    ),
    StructuralFormSpec(
        _F.INITIALS_PREFIX,
        "A non-final prefix of a dotted-initial run.",
        operand_relationships=("run start + dotted initial when another initial follows",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.LEADING_ZERO_SEQUENCE,
        "A sequence of digit fields beginning with a zero-prefixed field.",
        operand_relationships=(
            "zero-prefixed DIGIT + gap + DIGIT",
            "leading_zero_sequence + gap + DIGIT",
        ),
    ),
    StructuralFormSpec(
        _F.MATH_EXPRESSION,
        "A binary expression or extension built from numeric, single-letter, or math structures.",
        operand_relationships=(
            "math operand + operator + math operand",
            "math_expression + operator + math operand",
        ),
    ),
    StructuralFormSpec(
        _F.MATH_GROUP,
        "A math expression enclosed by a matching delimiter pair.",
        operand_relationships=("matching opening delimiter + math_expression + closing delimiter",),
    ),
    StructuralFormSpec(
        _F.MATH_POWER,
        "A math operand followed by an adjacent superscript digit or superscript digit sequence.",
        operand_relationships=("math operand + superscript SYMBOL/SUPERSCRIPT_NUMBER",),
    ),
    StructuralFormSpec(
        _F.MAGNITUDE,
        "A numeric amount combined with a language-specific magnitude modifier.",
        required_attributes=frozenset({"form", "scale"}),
        operand_relationships=("numeric amount + known magnitude modifier",),
    ),
    StructuralFormSpec(
        _F.MEASUREMENT,
        "A numeric amount followed by a percent sign or a language-specific unit.",
        operand_relationships=("numeric amount + '%'", "numeric amount + known language unit"),
    ),
    StructuralFormSpec(
        _F.MIXED_FRACTION,
        "An integer part followed by a slash fraction or fraction glyph.",
        operand_relationships=("DIGIT + slash_fraction", "DIGIT + fraction-glyph SYMBOL"),
    ),
    StructuralFormSpec(
        _F.MONEY,
        "A numeric amount followed by a known language-specific currency token.",
        operand_relationships=("numeric amount + known language currency",),
    ),
    StructuralFormSpec(
        _F.NUMBERED_IDENTIFIER,
        "A number marker and digit field, optionally extended by a separator and digits.",
        operand_relationships=("N/№ + DIGIT", "numbered_identifier + hyphen/slash + DIGIT"),
    ),
    StructuralFormSpec(
        _F.NUMERIC_DATE,
        "Three dot- or slash-separated numeric fields accepted by coarse calendar checks.",
        operand_relationships=(
            "short field + dot/slash + short field + same separator + four-digit year",
            "four-digit year + dot/slash + short field + same separator + short field",
        ),
    ),
    StructuralFormSpec(
        _F.NUMERIC_FIELD_SEQUENCE,
        "Three tightly delimited digit fields with one four-digit outer field.",
        operand_relationships=(
            "dot_pair/slash_pair + matching separator + DIGIT with widths 4–1/2–1/2 or 1/2–1/2–4",
        ),
    ),
    StructuralFormSpec(
        _F.NUMERIC_RANGE,
        "Two numeric operands joined by a dash.",
        operand_relationships=("numeric operand + range dash + numeric operand",),
    ),
    StructuralFormSpec(
        _F.ORDINAL_SUFFIX,
        "A numeric operand followed by a hyphen and a known Ukrainian ordinal suffix.",
        operand_relationships=("numeric operand + hyphen + known ordinal suffix",),
    ),
    StructuralFormSpec(
        _F.QUOTED_LITERAL,
        "A quoted punctuation, symbol, mark, or digit payload through its matching closer.",
        operand_relationships=("quoted_literal_prefix + literal piece through closing quote",),
    ),
    StructuralFormSpec(
        _F.QUOTED_LITERAL_PREFIX,
        "An open quoted literal prefix retained for incremental composition.",
        required_attributes=frozenset({"form", "closing_quote_offset"}),
        operand_relationships=("open quote + literal piece before matching closer",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.QUANTITY,
        "A numeric amount, optionally with a magnitude, followed by a unit or percent sign.",
        operand_relationships=(
            "numeric amount + unit/percent",
            "magnitude + unit",
        ),
    ),
    StructuralFormSpec(
        _F.QUANTITY_RANGE,
        "A numeric range with a shared unit, percent sign, or supported currency marker.",
        operand_relationships=(
            "numeric_range + shared unit/percent/suffix currency",
            "prefix currency + numeric_range",
        ),
    ),
    StructuralFormSpec(
        _F.SIGNED_NUMBER,
        "A unary sign attached to an unsigned numeric operand.",
        operand_relationships=("unary sign + unsigned numeric operand",),
    ),
    StructuralFormSpec(
        _F.SLASH_FRACTION,
        "Digit fields or superscript/subscript digit fields joined by a slash or fraction slash.",
        operand_relationships=(
            "DIGIT + slash/fraction slash + DIGIT",
            "superscript_number + fraction slash + subscript_number",
        ),
    ),
    StructuralFormSpec(
        _F.SLASH_PAIR,
        "Two digit fields of one, two, or four digits joined tightly by an ASCII slash.",
        operand_relationships=("DIGIT + ASCII slash + DIGIT",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.SUBSCRIPT_NUMBER,
        "Two or more adjacent Unicode subscript digits.",
        operand_relationships=("subscript digit/SYMBOL + adjacent subscript digit/SYMBOL",),
    ),
    StructuralFormSpec(
        _F.SUPERSCRIPT_NUMBER,
        "Two or more adjacent Unicode superscript digits.",
        operand_relationships=("superscript digit/SYMBOL + adjacent superscript digit/SYMBOL",),
    ),
    StructuralFormSpec(
        _F.TELEPHONE_AREA,
        "A short digit field enclosed by attached parentheses.",
        operand_relationships=("opening parenthesis + digit field + closing parenthesis",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.TELEPHONE_EXTENSION,
        "A telephone-like numeric body followed by a written extension marker and digits.",
        operand_relationships=("grouped or compact body + extension marker + digit field",),
    ),
    StructuralFormSpec(
        _F.TELEPHONE_GROUPS,
        "A bounded sequence of digit groups with possible telephone separators or prefixes.",
        operand_relationships=(
            "digit, signed prefix, delimited pair or earlier groups + next digit group",
            "optional signed prefix + parenthesized field + subscriber groups",
        ),
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.TELEPHONE_URI,
        "An attached tel scheme and numeric body, with supported URI parameters.",
        operand_relationships=(
            "tel + colon + compact or visually delimited numeric body",
            "telephone_uri prefix + semicolon + context or extension parameter",
        ),
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.TEMPERATURE,
        "A numeric field or range followed by an accepted degree and scale notation.",
        operand_relationships=("numeric amount/range + degree symbol + C/F scale",),
    ),
    StructuralFormSpec(
        _F.UNIT_COMPOUND,
        "A numeric amount followed by two known units joined by a unit-product separator.",
        operand_relationships=("numeric amount + unit + middle dot + unit",),
    ),
    StructuralFormSpec(
        _F.UNIT_RATE,
        "A numeric amount followed by two known units joined by a slash.",
        operand_relationships=("numeric amount + numerator unit + slash + denominator unit",),
    ),
    StructuralFormSpec(
        _F.URL_AUTHORITY,
        "A scheme with its host and optional port.",
        operand_relationships=("url_scheme + domain/IP/localhost + optional colon and port",),
        produced_as_intermediate=True,
    ),
    *(
        StructuralFormSpec(
            form,
            description,
            required_attributes=frozenset({"form", "closers"}),
            operand_relationships=(relationship, "same phase + approved URL atom"),
            produced_as_intermediate=True,
        )
        for form, description, relationship in (
            (
                _F.URL_PATH,
                "An authority or bare domain with slash-separated path text.",
                "authority/domain + slash",
            ),
            (
                _F.URL_QUERY,
                "A URL with a question-mark query and optional parameter separators.",
                "authority/domain/path + question mark",
            ),
            (_F.URL_FRAGMENT, "A URL with a hash fragment.", "authority/domain/path/query + hash"),
        )
    ),
    StructuralFormSpec(
        _F.URL_SCHEME,
        "A supported network scheme followed by a colon and two slashes.",
        operand_relationships=("scheme word + ':' + '/' + '/'",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.DATE_RANGE,
        "Date, year or date-time endpoints joined by a range separator.",
        operand_relationships=("date/year/date-time + range dash + compatible endpoint",),
    ),
    StructuralFormSpec(
        _F.ISO_TIME,
        "A T marker immediately followed by clock fields.",
        operand_relationships=("T + colon_fields",),
    ),
    StructuralFormSpec(
        _F.ISO_DATETIME,
        "Year-first hyphen date fields attached to an ISO-like time.",
        operand_relationships=("numeric_field_sequence + iso_time/zoned_time",),
    ),
    StructuralFormSpec(
        _F.LEXICAL_DATE,
        "A day field or day range and lexical month, optionally followed by a year.",
        operand_relationships=(
            "short DIGIT/numeric_range + month WORD",
            "month-ending lexical_date + four-digit field/year_expression",
        ),
    ),
    StructuralFormSpec(
        _F.TIMEZONE,
        "A UTC or GMT marker followed by a signed offset.",
        operand_relationships=("UTC/GMT + utc_offset",),
    ),
    StructuralFormSpec(
        _F.UTC_OFFSET,
        "A sign attached to a two-field colon offset for use in a zone or ISO time.",
        operand_relationships=("sign + colon_fields",),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
    StructuralFormSpec(
        _F.YEAR_EXPRESSION,
        "A four-digit field or year range followed by a lexical year marker.",
        operand_relationships=("four-digit field/numeric_range + year marker, optionally dotted",),
    ),
    StructuralFormSpec(
        _F.ZONED_TIME,
        "Clock fields with a recognized zone marker or offset.",
        operand_relationships=("iso_time + utc_offset/Z", "colon_fields + timezone"),
    ),
    StructuralFormSpec(
        _F.VERSION_PREFIX,
        "A v/V prefix attached to a digit field, optionally through a dot.",
        operand_relationships=("v/V WORD + DIGIT", "v/V WORD + dot + DIGIT"),
        produced_as_candidate=False,
        produced_as_intermediate=True,
    ),
)


def builtin_structural_form_registry() -> StructuralFormRegistry:
    """Return a fresh registry preloaded with the immutable built-in specifications."""
    return StructuralFormRegistry(BUILTIN_STRUCTURAL_FORM_SPECS)


NUMERIC_FORM_IDS = (
    _F.DECIMAL,
    _F.GROUPED,
    _F.LEADING_ZERO_SEQUENCE,
    _F.SLASH_FRACTION,
    _F.MIXED_FRACTION,
    _F.SUBSCRIPT_NUMBER,
    _F.SUPERSCRIPT_NUMBER,
)
IDENTIFIER_FRAGMENT_FORM_IDS = (
    _F.IDENTIFIER_FRAGMENT,
    _F.NUMBERED_IDENTIFIER,
    _F.VERSION_PREFIX,
    _F.DOTTED_VERSION,
)


@dataclass(frozen=True, slots=True)
class StructuralFormPredicate:
    """Callable rule predicate that also exposes its structural dependencies."""

    form_ids: tuple[str, ...]
    predicate: Callable[[Any], bool]

    def __call__(self, context: Any) -> bool:
        return self.predicate(context)


def structural_form_predicate(*forms: StructuralFormId | str) -> StructuralFormPredicate:
    form_ids = tuple(structural_form_id(form) for form in forms)
    accepted = frozenset(form_ids)

    def matches(context: Any) -> bool:
        hypothesis = getattr(getattr(context, "operand", None), "hypothesis", None)
        if hypothesis is None:
            return False
        current = hypothesis.attributes.get("form")
        return isinstance(current, str) and current in accepted

    return StructuralFormPredicate(form_ids, matches)


def structural_form_guard(
    predicate: Callable[[Any], bool], *forms: StructuralFormId | str
) -> StructuralFormPredicate:
    return StructuralFormPredicate(tuple(structural_form_id(form) for form in forms), predicate)


def has_structural_form(context: Any, *forms: StructuralFormId | str) -> bool:
    hypothesis = getattr(getattr(context, "operand", None), "hypothesis", None)
    return hypothesis_has_form(hypothesis, *forms)


def hypothesis_has_form(hypothesis: Any, *forms: StructuralFormId | str) -> bool:
    if hypothesis is None:
        return False
    current = hypothesis.attributes.get("form")
    return isinstance(current, str) and any(current == structural_form_id(form) for form in forms)


def is_decimal(context: Any) -> bool:
    return has_structural_form(context, _F.DECIMAL)


def is_grouped_number(context: Any) -> bool:
    return has_structural_form(context, _F.GROUPED)


def is_fraction(context: Any) -> bool:
    operand = context.operand
    if operand.hypothesis is not None:
        return has_structural_form(context, _F.SLASH_FRACTION, _F.MIXED_FRACTION)
    return "fraction" in operand.attributes


def is_signed_number(context: Any) -> bool:
    return has_structural_form(context, _F.SIGNED_NUMBER)


def is_numeric_range(context: Any) -> bool:
    return has_structural_form(context, _F.NUMERIC_RANGE)


def is_delimited_fields(context: Any) -> bool:
    return has_structural_form(context, _F.COLON_FIELDS)


def is_identifier_fragment(context: Any, *forms: StructuralFormId | str) -> bool:
    accepted = forms or IDENTIFIER_FRAGMENT_FORM_IDS
    return has_structural_form(context, *accepted)


def is_numeric_operand(context: Any, *, allow_range: bool = False, allow_sign: bool = True) -> bool:
    operand = context.operand
    if operand.type is NodeType.DIGIT:
        return True
    if operand.hypothesis is not None:
        return (
            is_decimal(context)
            or is_grouped_number(context)
            or is_fraction(context)
            or (allow_sign and is_signed_number(context))
            or (allow_range and is_numeric_range(context))
        )
    return (
        is_fraction(context)
        or "roman_value" in operand.attributes
        or (
            "digit_value" in operand.attributes
            and (operand.attributes.get("superscript") or operand.attributes.get("subscript"))
        )
    )


def numeric_operand_predicate(
    *, allow_range: bool = False, allow_sign: bool = True
) -> StructuralFormPredicate:
    forms = list(NUMERIC_FORM_IDS)
    if allow_sign:
        forms.append(_F.SIGNED_NUMBER)
    if allow_range:
        forms.append(_F.NUMERIC_RANGE)
    return structural_form_guard(
        lambda context: is_numeric_operand(context, allow_range=allow_range, allow_sign=allow_sign),
        *forms,
    )
