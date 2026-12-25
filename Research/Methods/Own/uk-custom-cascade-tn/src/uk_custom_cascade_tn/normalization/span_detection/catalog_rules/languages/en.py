from ._shared import register_amount_rules, register_foundation


def register_base(rules, features, resources):
    register_foundation("en", features, resources)
    register_amount_rules("en", rules)
