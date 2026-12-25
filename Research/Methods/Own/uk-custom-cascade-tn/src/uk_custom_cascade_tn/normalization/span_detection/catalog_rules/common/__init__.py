from dataclasses import replace

from . import (
    dates,
    electronic,
    identifiers,
    initials,
    math,
    numeric,
    quantities,
    quoted_literals,
    telephone,
    temporal,
)
from .anchors import register as register_anchors


def register(rules):
    register_anchors(rules)
    # Keep family registration explicit and deterministic. Runtime ordering remains
    # RuleRegistry's approved (-priority, rule_id) order.
    families = (
        numeric,
        dates,
        temporal,
        identifiers,
        electronic,
        telephone,
        quantities,
        math,
        quoted_literals,
        initials,
    )
    for family in families:
        for rule in family.rules():
            rules.register_composition_rule(
                replace(rule, id=f"common.{rule.id}"),
                rule_set="common",
            )
