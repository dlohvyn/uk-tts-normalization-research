"""Default Span Detection v2 registries and built-in catalog entry point."""

from .catalog_rules.common import register as register_common_rules
from .catalog_rules.features import register_common_features, register_structural_features
from .catalog_rules.languages import en, uk
from .catalog_rules.resources import register_common_resources
from .registry import FeatureRegistry, ResourceRegistry, RuleRegistry


def default_registries():
    rules, features, resources = RuleRegistry(), FeatureRegistry(), ResourceRegistry()
    register_common_features(features)
    register_structural_features(features)
    register_common_resources(resources)
    register_common_rules(rules)
    uk.register_base(rules, features, resources)
    en.register_base(rules, features, resources)
    uk.register_extensions(rules)
    uk.register_anchors(rules)
    return rules, features, resources
