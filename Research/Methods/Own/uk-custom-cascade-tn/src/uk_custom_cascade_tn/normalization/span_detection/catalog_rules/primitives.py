import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..contracts import CompositionRule, NodeMatcher, NodeType, RuleDependencies
from ..structural_forms import (
    StructuralFormId,
    has_structural_form,
    numeric_operand_predicate,
    structural_form_guard,
    structural_form_id,
    structural_form_predicate,
)

_DIGIT, _WORD, _SYMBOL, _SEQUENCE = NodeType


@dataclass(frozen=True, slots=True)
class _Condition:
    predicate: Callable[[Any], bool]

    def evaluate(self, context):
        return self.predicate(context)


@dataclass(frozen=True, slots=True)
class _AttributeBuilder:
    callback: Callable[[Any], dict]

    def build(self, context):
        return self.callback(context)


def _operand(types, *predicates):
    return NodeMatcher(frozenset(types), tuple(_Condition(predicate) for predicate in predicates))


def _literal(*values):
    return _operand((_SYMBOL,), lambda context: context.surface() in values)


def _shape(text_pattern):
    pattern = re.compile(text_pattern)
    return lambda context: pattern.fullmatch(context.surface()) is not None


def _known(*resources, casefold=False):
    def matches(context):
        text = context.surface()
        key = text.casefold() if casefold else text
        return all(key in context.static.resources.get(resource) for resource in resources)

    return _operand((_WORD,), matches)


def _hypothesis(*forms):
    return _operand(
        (_SEQUENCE,),
        structural_form_predicate(*forms),
    )


def _hypothesis_shape(form, pattern):
    matches = _shape(pattern)
    return _operand(
        (_SEQUENCE,),
        structural_form_guard(lambda ctx: has_structural_form(ctx, form) and matches(ctx), form),
    )


_NUMERIC = _operand((_DIGIT, _SEQUENCE, _SYMBOL, _WORD), numeric_operand_predicate())

_MEASUREMENT_AMOUNT = _operand(_NUMERIC.types, numeric_operand_predicate(allow_range=True))

_DIGITS = _operand((_DIGIT,))


def _length(*lengths):
    return _operand((_DIGIT,), lambda context: len(context.surface()) in lengths)


def _composition(
    id,
    form: StructuralFormId | str,
    pattern,
    *guards,
    priority=0,
    candidate=True,
    dependencies=None,
    builder=None,
):
    return CompositionRule(
        id,
        priority,
        pattern,
        tuple(_Condition(guard) for guard in guards),
        {"form": structural_form_id(form)},
        attribute_builder=_AttributeBuilder(builder) if builder is not None else None,
        is_candidate=candidate,
        dependencies=dependencies or RuleDependencies(),
    )
