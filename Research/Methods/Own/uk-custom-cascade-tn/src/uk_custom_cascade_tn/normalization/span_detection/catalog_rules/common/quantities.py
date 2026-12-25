"""Shared quantity composition with language-specific lexical resources."""

from ...contracts import RuleDependencies
from ...structural_forms import (
    NUMERIC_FORM_IDS,
    has_structural_form,
    is_numeric_operand,
    structural_form_guard,
)
from ...structural_forms import (
    StructuralFormId as F,
)
from ..connectors import (
    _DOT,
    _NUMERIC_SIGN,
    _all_tight,
    _horizontal_or_tight,
)
from ..primitives import (
    _NUMERIC,
    _SYMBOL,
    _WORD,
    _composition,
    _hypothesis,
    _known,
    _literal,
    _operand,
)
from .electronic_parts._shared import nearby, word_char

_CURRENCY_SYMBOLS = frozenset("$€£¥₴₽₹₩₺")
_RANGE = _hypothesis(F.NUMERIC_RANGE)
_MULTIPLICATION = _literal("×")
_UNIT_PRODUCT = _literal("·", "⋅")


def _amount(*, allow_range=False, allow_magnitude=True):
    forms = (*NUMERIC_FORM_IDS, F.SIGNED_NUMBER)
    if allow_range:
        forms += (F.NUMERIC_RANGE,)
    if allow_magnitude:
        forms += (F.MAGNITUDE,)
    return _operand(
        _NUMERIC.types,
        structural_form_guard(
            lambda context: (
                is_numeric_operand(context, allow_range=allow_range, allow_sign=True)
                or (allow_magnitude and has_structural_form(context, F.MAGNITUDE))
            ),
            *forms,
        ),
    )


def _symbol(context):
    return context.surface() in _CURRENCY_SYMBOLS


def _currency_symbol():
    return _operand((_SYMBOL,), _symbol)


def _currency_edges(context):
    first, last = context.operands[0], context.operands[-1]
    previous = nearby(context.static, first.start, -1)
    following = nearby(context.static, last.end, 0)
    return not word_char(previous) and not word_char(following)


def _horizontal_gap(context):
    return _horizontal_or_tight(context.gap(0))


def _required_horizontal_gap(context):
    gap = context.gap(0)
    return bool(gap) and _horizontal_or_tight(gap)


def _money_rules():
    currency = _known("common.currency_codes")
    symbol = _currency_symbol()
    return (
        _composition(
            "quantity_currency_symbol_prefix",
            F.MONEY,
            (symbol, _amount()),
            _all_tight,
            _currency_edges,
        ),
        _composition(
            "quantity_currency_signed_symbol_prefix",
            F.MONEY,
            (_NUMERIC_SIGN, symbol, _amount()),
            _all_tight,
            _currency_edges,
        ),
        _composition(
            "quantity_currency_symbol_suffix",
            F.MONEY,
            (_amount(), symbol),
            _horizontal_gap,
            _currency_edges,
        ),
        _composition(
            "quantity_currency_code_prefix",
            F.MONEY,
            (currency, _amount()),
            _required_horizontal_gap,
            _currency_edges,
            dependencies=RuleDependencies(required_resources=("common.currency_codes",)),
        ),
        _composition(
            "quantity_currency_code_suffix",
            F.MONEY,
            (_amount(), currency),
            _required_horizontal_gap,
            _currency_edges,
            dependencies=RuleDependencies(required_resources=("common.currency_codes",)),
        ),
        _composition(
            "quantity_currency_range_symbol_prefix",
            F.QUANTITY_RANGE,
            (symbol, _RANGE),
            _all_tight,
            _currency_edges,
        ),
        _composition(
            "quantity_currency_range_symbol_suffix",
            F.QUANTITY_RANGE,
            (_RANGE, symbol),
            _horizontal_gap,
            _currency_edges,
        ),
        _composition(
            "quantity_currency_range_code_prefix",
            F.QUANTITY_RANGE,
            (currency, _RANGE),
            _required_horizontal_gap,
            _currency_edges,
            dependencies=RuleDependencies(required_resources=("common.currency_codes",)),
        ),
        _composition(
            "quantity_currency_range_code_suffix",
            F.QUANTITY_RANGE,
            (_RANGE, currency),
            _required_horizontal_gap,
            _currency_edges,
            dependencies=RuleDependencies(required_resources=("common.currency_codes",)),
        ),
    )


def _temperature_rules():
    degree = _literal("°")
    attached_scale = _operand((_WORD,), lambda context: context.surface() in {"C", "F", "K"})
    standalone_scale = _literal("℃", "℉", "K")
    number = _amount(allow_range=True)

    def degree_gap(context):
        return _horizontal_or_tight(context.gap(0)) and context.gap(1) == ""

    return (
        _composition(
            "quantity_percent",
            F.QUANTITY,
            (_amount(), _literal("%")),
            _all_tight,
        ),
        _composition(
            "quantity_percent_range",
            F.QUANTITY_RANGE,
            (_RANGE, _literal("%")),
            _all_tight,
        ),
        _composition(
            "quantity_temperature_scale",
            F.TEMPERATURE,
            (number, degree, attached_scale),
            degree_gap,
        ),
        _composition(
            "quantity_temperature_symbol",
            F.TEMPERATURE,
            (number, standalone_scale),
            _all_tight,
        ),
    )


def rules():
    return (*_money_rules(), *_temperature_rules())


def language_rules(language):
    unit_resource = f"{language}.quantity_units"
    currency_resource = f"{language}.quantity_currencies"
    magnitude_resource = f"{language}.magnitude_modifiers"
    dotted_magnitude_resource = f"{language}.dotted_magnitude_modifiers"
    unit = _known(unit_resource, casefold=language == "uk")
    currency = _known(currency_resource, casefold=language == "uk")
    magnitude = _known(magnitude_resource, casefold=True)
    dotted_magnitude = _known(dotted_magnitude_resource, casefold=True)
    number = _amount(allow_magnitude=False)
    amount = _amount()
    ranged_amount = _hypothesis(F.NUMERIC_RANGE)
    dependencies = lambda *resources: RuleDependencies(required_resources=resources)

    def scale(context):
        values = context.static.resources.get(magnitude_resource)
        return {"scale": values[context.surface(1).casefold()]}

    def horizontal(context):
        return _horizontal_or_tight(context.gap(0))

    def dotted_magnitude_gaps(context):
        return _required_horizontal_gap(context) and context.gap(1) == ""

    def rate_gap(context):
        return (
            _horizontal_or_tight(context.gap(0))
            and not context.gap(0).strip()
            and context.gap(1) == ""
            and context.gap(2) == ""
        )

    def compound_gap(context):
        return _horizontal_or_tight(context.gap(0)) and all(
            context.gap(index) == "" for index in (1, 2)
        )

    def dimension_gaps(context):
        return (
            _horizontal_or_tight(context.gap(0))
            and _horizontal_or_tight(context.gap(1))
            and _horizontal_or_tight(context.gap(2))
        )

    return (
        _composition(
            f"{language}.quantity_magnitude",
            F.MAGNITUDE,
            (number, magnitude),
            _required_horizontal_gap,
            builder=scale,
            dependencies=dependencies(magnitude_resource),
        ),
        _composition(
            f"{language}.quantity_magnitude_dotted",
            F.MAGNITUDE,
            (number, dotted_magnitude, _DOT),
            dotted_magnitude_gaps,
            builder=scale,
            dependencies=dependencies(magnitude_resource, dotted_magnitude_resource),
        ),
        _composition(
            f"{language}.quantity_unit",
            F.QUANTITY,
            (amount, unit),
            horizontal,
            dependencies=dependencies(unit_resource),
        ),
        _composition(
            f"{language}.quantity_currency_word",
            F.MONEY,
            (amount, currency),
            horizontal,
            dependencies=dependencies(currency_resource),
        ),
        _composition(
            f"{language}.quantity_range_unit",
            F.QUANTITY_RANGE,
            (ranged_amount, unit),
            horizontal,
            dependencies=dependencies(unit_resource),
        ),
        _composition(
            f"{language}.quantity_unit_rate",
            F.UNIT_RATE,
            (amount, unit, _literal("/"), unit),
            rate_gap,
            dependencies=dependencies(unit_resource),
        ),
        _composition(
            f"{language}.quantity_compound_unit",
            F.UNIT_COMPOUND,
            (amount, unit, _UNIT_PRODUCT, unit),
            compound_gap,
            dependencies=dependencies(unit_resource),
        ),
        _composition(
            f"{language}.quantity_dimension",
            F.DIMENSION,
            (number, _MULTIPLICATION, number, unit),
            dimension_gaps,
            dependencies=dependencies(unit_resource),
        ),
    )
