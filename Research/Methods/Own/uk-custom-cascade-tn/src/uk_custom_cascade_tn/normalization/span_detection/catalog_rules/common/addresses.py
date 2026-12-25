"""Bounded address composition parameterized by language resources."""

import re

from ...contracts import NodeType, RuleDependencies
from ...structural_forms import StructuralFormId as F
from ...structural_forms import has_structural_form
from ..connectors import (
    _COMMA,
    _DOT,
    _HYPHEN,
    _all_tight,
    _attached_left,
    _gap_at,
    _horizontal_or_tight,
)
from ..primitives import (
    _DIGITS,
    _composition,
    _hypothesis,
    _known,
    _length,
    _literal,
    _operand,
)

_DIGIT, _SEQUENCE = NodeType.DIGIT, NodeType.SEQUENCE
_SLASH = _literal("/")
_WORD_TOKEN = _operand((NodeType.WORD,))
_HOUSE_FIELD = re.compile(r"\d{1,6}")
_HOUSE_NUMBER = re.compile(r"\d{1,6}(?:/\d{1,3}|-[A-ZА-ЯҐЄІЇ])?")
_UNIT_IDENTIFIER = re.compile(r"(?:[A-ZА-ЯҐЄІЇ]{1,4}[-_]?\d{1,5}|\d{1,5}[-_][A-ZА-ЯҐЄІЇ]{1,3})")
_HOUSE_SUFFIX_LETTER = _operand(
    (NodeType.WORD,), lambda context: len(context.surface()) == 1 and context.surface().isupper()
)


def _is_house_value(context):
    text = context.surface()
    following = context.static.source_text[context.operand.end : context.operand.end + 2]
    if following and following[0] in "/-‐‑–":
        return False
    if following.startswith(".") and following[1:2].isdigit():
        return False
    if following.startswith(",") and following[1:2].isdigit():
        return False
    if context.operand.type is _DIGIT:
        return _HOUSE_FIELD.fullmatch(text) is not None
    return (
        has_structural_form(context, F.ADDRESS_NUMBER) and _HOUSE_NUMBER.fullmatch(text) is not None
    )


_HOUSE_VALUE = _operand((_DIGIT, _SEQUENCE), _is_house_value)


def _is_unit_value(context):
    if _is_house_value(context):
        return True
    return (
        context.operand.type is _SEQUENCE
        and has_structural_form(context, F.IDENTIFIER, F.NUMBERED_IDENTIFIER)
        and _UNIT_IDENTIFIER.fullmatch(context.surface()) is not None
    )


_UNIT_VALUE = _operand((_DIGIT, _SEQUENCE), _is_unit_value)


def _resources(language, key):
    return f"{language}.address_{key}"


def _horizontal(gap):
    return bool(gap) and _horizontal_or_tight(gap)


def _uppercase_word(context, position):
    text = context.surface(position)
    return bool(text) and text[0].isupper() and any(char.isalpha() for char in text)


def _name_seed(context):
    return _uppercase_word(context, 1) and _horizontal(context.gap(0))


def _name_extension(context):
    # Marker plus no more than three name words; extension words stay proper-name shaped.
    word_count = len(re.findall(r"[^\W\d_]+", context.surface(0)))
    return word_count < 4 and _uppercase_word(context, 1) and _horizontal(context.gap(0))


def _postal_code(context):
    return (
        len(context.surface(1)) == 5
        and context.surface(1).isascii()
        and context.surface(1).isdigit()
    )


def _comma_left(context):
    return context.gap(0) == ""


def _comma_right(context):
    return _horizontal_or_tight(context.gap(1))


def _marker_rules(language, resource_key, form, stem):
    resource = _resources(language, resource_key)
    marker = _known(resource, casefold=True)
    dependency = RuleDependencies(required_resources=(resource,))
    return _composition(
        f"{language}.address_{stem}_marker_dotted",
        form,
        (marker, _DOT),
        _attached_left(1),
        candidate=False,
        dependencies=dependency,
    )


def language_rules(language):
    """Return address rules whose lexical marker sets come from ``language`` resources."""
    street_marker = _known(_resources(language, "street_markers"), casefold=True)
    dotted_street_marker = _hypothesis(F.ADDRESS_STREET_MARKER)
    locality_marker = _known(_resources(language, "locality_markers"), casefold=True)
    dotted_locality_marker = _hypothesis(F.ADDRESS_LOCALITY_MARKER)
    building_marker = _hypothesis(F.ADDRESS_BUILDING_MARKER)
    unit_marker = _hypothesis(F.ADDRESS_UNIT_MARKER)
    postal_marker = _hypothesis(F.ADDRESS_POSTAL_MARKER)
    street = _hypothesis(F.ADDRESS_STREET)
    locality = _hypothesis(F.ADDRESS_LOCALITY)
    building = _hypothesis(F.ADDRESS_BUILDING)
    unit = _hypothesis(F.ADDRESS_UNIT)
    postal = _hypothesis(F.ADDRESS_POSTAL)
    address = _hypothesis(F.ADDRESS)
    digits_1_6 = _length(1, 2, 3, 4, 5, 6)

    rules = [
        _marker_rules(language, "street_markers", F.ADDRESS_STREET_MARKER, "street"),
        _marker_rules(language, "locality_markers", F.ADDRESS_LOCALITY_MARKER, "locality"),
        _marker_rules(language, "building_markers", F.ADDRESS_BUILDING_MARKER, "building"),
        _marker_rules(language, "unit_markers", F.ADDRESS_UNIT_MARKER, "unit"),
        _marker_rules(language, "postal_markers", F.ADDRESS_POSTAL_MARKER, "postal"),
        _composition(
            f"{language}.address_postal_marker_phrase",
            F.ADDRESS_POSTAL_MARKER,
            (
                _known(_resources(language, "postal_prefixes"), casefold=True),
                _known(_resources(language, "postal_markers"), casefold=True),
            ),
            _gap_at(0, _horizontal),
            candidate=False,
            dependencies=RuleDependencies(
                required_resources=(
                    _resources(language, "postal_prefixes"),
                    _resources(language, "postal_markers"),
                )
            ),
        ),
        _composition(
            f"{language}.address_street_name",
            F.ADDRESS_STREET,
            (street_marker, _WORD_TOKEN),
            _name_seed,
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "street_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_street_name_dotted",
            F.ADDRESS_STREET,
            (dotted_street_marker, _WORD_TOKEN),
            _name_seed,
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "street_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_street_name_extend",
            F.ADDRESS_STREET,
            (street, _WORD_TOKEN),
            _name_extension,
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "street_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_locality_name",
            F.ADDRESS_LOCALITY,
            (locality_marker, _WORD_TOKEN),
            _name_seed,
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "locality_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_locality_name_dotted",
            F.ADDRESS_LOCALITY,
            (dotted_locality_marker, _WORD_TOKEN),
            _name_seed,
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "locality_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_locality_name_extend",
            F.ADDRESS_LOCALITY,
            (locality, _WORD_TOKEN),
            _name_extension,
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "locality_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_number_slash",
            F.ADDRESS_NUMBER,
            (_DIGITS, _SLASH, _DIGITS),
            lambda context: 1 <= len(context.surface(0)) <= 6 and 1 <= len(context.surface(2)) <= 3,
            _all_tight,
            candidate=False,
        ),
        _composition(
            f"{language}.address_number_suffix",
            F.ADDRESS_NUMBER,
            (digits_1_6, _HYPHEN, _HOUSE_SUFFIX_LETTER),
            _all_tight,
            candidate=False,
        ),
        _composition(
            f"{language}.address_building",
            F.ADDRESS_BUILDING,
            (_known(_resources(language, "building_markers"), casefold=True), _HOUSE_VALUE),
            _gap_at(0, _horizontal),
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "building_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_building_dotted",
            F.ADDRESS_BUILDING,
            (building_marker, _HOUSE_VALUE),
            _gap_at(0, _horizontal),
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "building_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_unit",
            F.ADDRESS_UNIT,
            (_known(_resources(language, "unit_markers"), casefold=True), _UNIT_VALUE),
            _gap_at(0, _horizontal),
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "unit_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_unit_dotted",
            F.ADDRESS_UNIT,
            (unit_marker, _UNIT_VALUE),
            _gap_at(0, _horizontal),
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "unit_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_postal_code",
            F.ADDRESS_POSTAL,
            (_known(_resources(language, "postal_markers"), casefold=True), _length(5)),
            _postal_code,
            _gap_at(0, _horizontal),
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "postal_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_postal_code_marked",
            F.ADDRESS_POSTAL,
            (postal_marker, _length(5)),
            _postal_code,
            _gap_at(0, _horizontal),
            dependencies=RuleDependencies(
                required_resources=(_resources(language, "postal_markers"),)
            ),
        ),
        _composition(
            f"{language}.address_locality_street",
            F.ADDRESS,
            (locality, _COMMA, street),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_street_building",
            F.ADDRESS,
            (street, _COMMA, building),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_street_building_space",
            F.ADDRESS,
            (street, building),
            _gap_at(0, _horizontal),
        ),
        _composition(
            f"{language}.address_street_number",
            F.ADDRESS,
            (street, _COMMA, _HOUSE_VALUE),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_street_number_space",
            F.ADDRESS,
            (street, _HOUSE_VALUE),
            _gap_at(0, _horizontal),
        ),
        _composition(
            f"{language}.address_street_unit",
            F.ADDRESS,
            (street, _COMMA, unit),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_street_unit_space",
            F.ADDRESS,
            (street, unit),
            _gap_at(0, _horizontal),
        ),
        _composition(
            f"{language}.address_extend_building",
            F.ADDRESS,
            (address, _COMMA, building),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_extend_building_space",
            F.ADDRESS,
            (address, building),
            _gap_at(0, _horizontal),
        ),
        _composition(
            f"{language}.address_extend_unit",
            F.ADDRESS,
            (address, _COMMA, unit),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_extend_postal",
            F.ADDRESS,
            (address, _COMMA, postal),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_locality_postal",
            F.ADDRESS,
            (locality, _COMMA, postal),
            _comma_left,
            _comma_right,
        ),
        _composition(
            f"{language}.address_postal_locality",
            F.ADDRESS,
            (postal, _COMMA, locality),
            _comma_left,
            _comma_right,
        ),
    ]
    return tuple(rules)
