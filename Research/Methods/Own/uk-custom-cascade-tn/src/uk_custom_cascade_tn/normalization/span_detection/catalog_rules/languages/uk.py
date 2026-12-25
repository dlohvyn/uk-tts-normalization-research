import re

from ...contracts import AnchorRule, AnchorType, NodeContext, NodeType, RuleDependencies
from ...structural_forms import StructuralFormId as F
from ..common.addresses import language_rules as address_rules
from ..connectors import (
    _DOT,
    _HYPHEN,
    _RANGE_DASH,
    _attached_both,
    _attached_left,
    _gap_at,
    _horizontal_or_tight,
)
from ..primitives import (
    _MEASUREMENT_AMOUNT,
    _NUMERIC,
    _composition,
    _hypothesis,
    _hypothesis_shape,
    _known,
    _length,
    _operand,
)
from ._shared import register_amount_rules, register_foundation
from .uk_literals import explicit_letter_label

_DIGIT, _WORD, _SYMBOL, _SEQUENCE = NodeType
_SYMBOL_CUE = re.compile(
    r"\b(?:символ|знак|натисніть(?:[ \t]+клавішу)?|введіть|вставте)[ \t]*[:—–-]?[ \t]+$",
    re.IGNORECASE,
)


def _explicit_symbol(context: NodeContext) -> bool:
    if context.surface() not in {"#", "@", "*", "+", "=", "%", "©"}:
        return False
    text = context.static.source_text
    start, end = context.operand.start, context.operand.end
    following = text[end : end + 1]
    return (not following or following.isspace() or following in ".,;!?)]") and _SYMBOL_CUE.search(
        text[max(0, start - 64) : start]
    ) is not None


def _duration_rank(context):
    resource = context.static.resources.get("uk.duration_units")
    return {"last_unit_rank": resource[context.surface(1).casefold()]}


def _ordered_duration(context):
    left, right = context.operands
    left_rank = left.hypothesis.attributes.get("last_unit_rank")
    right_rank = right.hypothesis.attributes.get("last_unit_rank")
    return type(left_rank) is int and type(right_rank) is int and left_rank > right_rank


def _register_uk_suffixes(rules):
    abbreviation = _known("uk.dotted_abbreviations", casefold=True)
    rules.register_anchor_rule(
        AnchorRule(
            "uk.dotted_abbreviation_anchor",
            abbreviation,
            AnchorType.SECONDARY,
            dependencies=RuleDependencies(required_resources=("uk.dotted_abbreviations",)),
        ),
        rule_set="uk",
    )
    duration = _hypothesis(F.DURATION_PART, F.DURATION)
    duration_part = _hypothesis(F.DURATION_PART)
    duration_unit = _known("uk.duration_units", casefold=True)
    for rule in (
        _composition(
            "uk.abbreviation_period",
            F.ABBREVIATION,
            (abbreviation, _DOT),
            _attached_left(1),
            dependencies=RuleDependencies(required_resources=("uk.dotted_abbreviations",)),
        ),
        _composition(
            "uk.ordinal_suffix",
            F.ORDINAL_SUFFIX,
            (_NUMERIC, _HYPHEN, _known("uk.ordinal_suffixes", casefold=True)),
            _attached_both(1),
            dependencies=RuleDependencies(required_resources=("uk.ordinal_suffixes",)),
        ),
        _composition(
            "uk.duration_unit",
            F.DURATION_PART,
            (_MEASUREMENT_AMOUNT, duration_unit),
            dependencies=RuleDependencies(required_resources=("uk.duration_units",)),
            builder=_duration_rank,
        ),
        _composition(
            "uk.dotted_duration_unit",
            F.DURATION_PART,
            (
                _MEASUREMENT_AMOUNT,
                _known("uk.duration_units", "uk.dotted_duration_units", casefold=True),
                _DOT,
            ),
            _attached_left(2),
            dependencies=RuleDependencies(
                required_resources=("uk.duration_units", "uk.dotted_duration_units")
            ),
            builder=_duration_rank,
        ),
        _composition(
            "uk.duration_extend",
            F.DURATION,
            (duration, duration_part),
            _gap_at(0, str.isspace),
            _ordered_duration,
            builder=lambda ctx: {
                "last_unit_rank": ctx.operands[1].hypothesis.attributes["last_unit_rank"]
            },
        ),
        _composition("uk.duration_range", F.DURATION_RANGE, (duration, _RANGE_DASH, duration)),
    ):
        rules.register_composition_rule(rule, rule_set="uk")


def _register_calendar(rules):
    month_resource = "uk.calendar_months"
    year_resource = "uk.year_markers"
    month = _known(month_resource, casefold=True)
    year_marker = _known(year_resource, casefold=True)
    year = _length(4)
    year_range = _hypothesis_shape(
        F.NUMERIC_RANGE, r"\d{4}[ \t\u00a0\u202f]*[-–][ \t\u00a0\u202f]*\d{4}"
    )
    day_range = _hypothesis_shape(
        F.NUMERIC_RANGE, r"\d{1,2}[ \t\u00a0\u202f]*[-–][ \t\u00a0\u202f]*\d{1,2}"
    )
    lexical_date = _hypothesis(F.LEXICAL_DATE)
    marked_year = _hypothesis_shape(F.YEAR_EXPRESSION, r"\d{4}[^\S\r\n]+[^\W\d_]+\.?")

    def spaced(gap):
        return bool(gap) and _horizontal_or_tight(gap)

    def ends_in_month(context):
        return context.surface(0).split()[-1].casefold() in context.static.resources.get(
            month_resource
        )

    for rule in (
        _composition(
            "uk.temporal_month_day",
            F.LEXICAL_DATE,
            (_length(1, 2), month),
            _gap_at(0, spaced),
            dependencies=RuleDependencies(required_resources=(month_resource,)),
        ),
        _composition(
            "uk.temporal_month_day_range",
            F.LEXICAL_DATE,
            (day_range, month),
            _gap_at(0, spaced),
            dependencies=RuleDependencies(required_resources=(month_resource,)),
        ),
        _composition(
            "uk.temporal_month_day_year",
            F.LEXICAL_DATE,
            (lexical_date, year),
            _gap_at(0, spaced),
            ends_in_month,
            dependencies=RuleDependencies(required_resources=(month_resource,)),
        ),
        _composition(
            "uk.temporal_year",
            F.YEAR_EXPRESSION,
            (year, year_marker),
            _gap_at(0, spaced),
            dependencies=RuleDependencies(required_resources=(year_resource,)),
        ),
        _composition(
            "uk.temporal_year_range",
            F.YEAR_EXPRESSION,
            (year_range, year_marker),
            _gap_at(0, spaced),
            dependencies=RuleDependencies(required_resources=(year_resource,)),
        ),
        _composition(
            "uk.temporal_year_dotted",
            F.YEAR_EXPRESSION,
            (year, _known("uk.year_markers", "uk.dotted_duration_units", casefold=True), _DOT),
            _gap_at(0, spaced),
            _attached_left(2),
            dependencies=RuleDependencies(
                required_resources=(year_resource, "uk.dotted_duration_units")
            ),
        ),
        _composition(
            "uk.temporal_month_day_marked_year",
            F.LEXICAL_DATE,
            (lexical_date, marked_year),
            _gap_at(0, spaced),
            ends_in_month,
            dependencies=RuleDependencies(required_resources=(month_resource,)),
        ),
    ):
        rules.register_composition_rule(rule, rule_set="uk")


def register_base(rules, features, resources):
    register_foundation("uk", features, resources)
    register_amount_rules("uk", rules)


def register_extensions(rules):
    _register_uk_suffixes(rules)
    _register_calendar(rules)
    for rule in address_rules("uk"):
        rules.register_composition_rule(rule, rule_set="uk")


def register_anchors(rules):
    rules.register_anchor_rule(
        AnchorRule(
            "uk.explicit_letter_label",
            _operand(
                (_WORD,),
                lambda ctx: explicit_letter_label(
                    ctx.surface(),
                    ctx.static.source_text[max(0, ctx.operand.start - 100) : ctx.operand.start],
                ),
            ),
            AnchorType.PRIMARY,
            is_candidate=True,
        ),
        rule_set="uk",
    )
    rules.register_anchor_rule(
        AnchorRule(
            "uk.explicit_symbol",
            _operand((_SYMBOL,), _explicit_symbol),
            AnchorType.PRIMARY,
            is_candidate=True,
        ),
        rule_set="uk",
    )
    rules.register_anchor_rule(
        AnchorRule(
            "uk.known_abbreviation",
            _known("uk.abbreviations"),
            AnchorType.PRIMARY,
            is_candidate=True,
            dependencies=RuleDependencies(required_resources=("uk.abbreviations",)),
        ),
        rule_set="uk",
    )
    rules.register_anchor_rule(
        AnchorRule(
            "uk.uppercase_consonants",
            _operand(
                (_WORD,),
                lambda ctx: (
                    ctx.operand.attributes.get("case") == "upper"
                    and ctx.operand.attributes.get("uk.consonant_only", False)
                ),
            ),
            AnchorType.SECONDARY,
            is_candidate=True,
            dependencies=RuleDependencies(required_features=("case", "uk.consonant_only")),
        ),
        rule_set="uk",
    )
    address_resources = (
        "uk.address_street_markers",
        "uk.address_locality_markers",
        "uk.address_building_markers",
        "uk.address_unit_markers",
        "uk.address_postal_markers",
        "uk.address_postal_prefixes",
    )

    def is_address_marker(context):
        surface = context.surface().casefold()
        return any(surface in context.static.resources.get(key) for key in address_resources)

    rules.register_anchor_rule(
        AnchorRule(
            "uk.address_marker",
            _operand((_WORD,), is_address_marker),
            AnchorType.SECONDARY,
            dependencies=RuleDependencies(required_resources=address_resources),
        ),
        rule_set="uk",
    )
