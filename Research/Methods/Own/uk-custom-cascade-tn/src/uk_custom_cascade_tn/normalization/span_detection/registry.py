"""Validated registries and immutable per-request runtime preparation."""

from dataclasses import dataclass, replace
from types import MappingProxyType

from ._immutable import freeze, freeze_attributes
from .contracts import (
    AgendaStrategy,
    AnchorRule,
    AnchorType,
    CompositionRule,
    ConfigurationError,
    DependencyPolicy,
    DetectionConfig,
    DetectionRuntime,
    DiagnosticsLevel,
    DisabledRule,
    FeatureProvider,
    NodeMatcher,
    NodeType,
    RuleDependencies,
    RuleErrorPolicy,
)


def _name(value):
    if type(value) is not str or not value.strip():
        raise ConfigurationError("Expected a nonempty registry ID or set name.")
    return value


def _names(values):
    if not isinstance(values, (list, tuple)):
        raise ConfigurationError("Expected a sequence of IDs or set names.")
    return tuple(dict.fromkeys(_name(name) for name in values))


class DetectionConfigValidator:
    def validate(self, config: DetectionConfig) -> DetectionConfig:
        if not isinstance(config, DetectionConfig):
            raise ConfigurationError("Expected DetectionConfig.")
        for name, minimum in (
            ("max_span_tokens", 1),
            ("max_composition_depth", 0),
            ("max_agenda_steps", 0),
        ):
            value = getattr(config, name)
            if value is not None and (type(value) is not int or value < minimum):
                raise ConfigurationError(f"{name} must be an integer >= {minimum} or None.")
        for key, enum in (
            ("agenda_strategy", AgendaStrategy),
            ("diagnostics_level", DiagnosticsLevel),
            ("dependency_policy", DependencyPolicy),
            ("rule_error_policy", RuleErrorPolicy),
        ):
            if not isinstance(getattr(config, key), enum):
                raise ConfigurationError(f"{key} requires {enum.__name__}.")
        _flags(config.profile_rule_time)
        chars = config.hard_boundary_chars
        if not isinstance(chars, (list, tuple)) or any(
            type(char) is not str or len(char) != 1 for char in chars
        ):
            raise ConfigurationError("Hard boundary characters must each be one code point.")
        return replace(
            config,
            rule_sets=_names(config.rule_sets),
            feature_sets=_names(config.feature_sets),
            enabled_rule_ids=(
                None if config.enabled_rule_ids is None else _names(config.enabled_rule_ids)
            ),
            disabled_rule_ids=_names(config.disabled_rule_ids),
            hard_boundary_chars=tuple(dict.fromkeys(chars)),
        )


def _flags(*values):
    if any(type(value) is not bool for value in values):
        raise ConfigurationError("Flags must be bool.")


def _register(records, key, value, override):
    if key in records and not override:
        raise ConfigurationError(f"Duplicate registry ID {key!r}.")
    records[key] = value


@dataclass(frozen=True, slots=True)
class _ResourceSnapshot:
    data: MappingProxyType

    def get(self, resource_id):
        return self.data[resource_id]

    def contains(self, resource_id):
        return resource_id in self.data


class ResourceRegistry:
    def __init__(self):
        self._resources = {}

    def register(self, resource_id, data, *, override=False):
        _name(resource_id)
        try:
            immutable = freeze(data)
        except (TypeError, ValueError, RecursionError) as error:
            raise ConfigurationError(f"Invalid resource {resource_id!r}: {error}") from error
        _register(self._resources, resource_id, immutable, override)

    def get(self, resource_id):
        return self._resources[resource_id]

    def contains(self, resource_id):
        return resource_id in self._resources

    def snapshot(self):
        return _ResourceSnapshot(MappingProxyType(self._resources.copy()))


class FeatureRegistry:
    def __init__(self):
        self._providers = {}

    def register(self, provider: FeatureProvider, *, override: bool = False) -> None:
        if not isinstance(provider, FeatureProvider) or not callable(
            getattr(provider.extractor, "extract", None)
        ):
            raise ConfigurationError("Expected a FeatureProvider with an extractor.")
        _name(provider.id)
        _name(provider.feature_set)
        provider = replace(
            provider,
            feature_keys=_names(provider.feature_keys),
            required_resources=_names(provider.required_resources),
        )
        _register(self._providers, provider.id, provider, override)

    def resolve(self, feature_sets: tuple[str, ...]) -> tuple[FeatureProvider, ...]:
        known_sets = {provider.feature_set for provider in self._providers.values()}
        unknown = sorted(set(feature_sets) - known_sets)
        if unknown:
            raise ConfigurationError(f"Unknown feature sets: {unknown}.")
        providers = tuple(
            provider
            for _, provider in sorted(self._providers.items())
            if provider.feature_set in feature_sets
        )
        keys = set()
        for provider in providers:
            collisions = sorted(keys.intersection(provider.feature_keys))
            if collisions:
                raise ConfigurationError(f"Conflicting feature keys: {collisions}.")
            keys.update(provider.feature_keys)
        return providers


def _conditions(conditions):
    if not isinstance(conditions, (list, tuple)) or any(
        not callable(getattr(condition, "evaluate", None)) for condition in conditions
    ):
        raise ConfigurationError("Conditions require an evaluate callback.")
    return tuple(conditions)


def _matcher(matcher, *, atomic):
    if (
        not isinstance(matcher, NodeMatcher)
        or not matcher.types
        or any(not isinstance(kind, NodeType) for kind in matcher.types)
    ):
        raise ConfigurationError("Expected a matcher with nonempty node types.")
    if atomic and NodeType.SEQUENCE in matcher.types:
        raise ConfigurationError("Anchor rules apply only to atomic nodes.")
    return NodeMatcher(frozenset(matcher.types), _conditions(matcher.conditions))


class RuleRegistry:
    def __init__(self):
        self._rules = {}

    def register_anchor_rule(self, rule: AnchorRule, *, rule_set="custom", override=False):
        if not isinstance(rule, AnchorRule) or not isinstance(rule.anchor_type, AnchorType):
            raise ConfigurationError("Expected an AnchorRule with an anchor type.")
        self._register(
            replace(rule, matcher=_matcher(rule.matcher, atomic=True)), rule_set, override
        )

    def register_composition_rule(
        self, rule: CompositionRule, *, rule_set="custom", override=False
    ):
        if (
            not isinstance(rule, CompositionRule)
            or not isinstance(rule.pattern, (list, tuple))
            or len(rule.pattern) < 2
        ):
            raise ConfigurationError("Composition requires two or more operand matchers.")
        if rule.attribute_builder is not None and not callable(
            getattr(rule.attribute_builder, "build", None)
        ):
            raise ConfigurationError("An attribute builder requires a build callback.")
        _flags(rule.is_composable)
        rule = replace(
            rule,
            pattern=tuple(_matcher(matcher, atomic=False) for matcher in rule.pattern),
            conditions=_conditions(rule.conditions),
        )
        self._register(rule, rule_set, override)

    def _register(self, rule, rule_set, override):
        _name(rule.id)
        _name(rule_set)
        _flags(rule.enabled, rule.is_candidate)
        if type(rule.priority) is not int or not isinstance(rule.dependencies, RuleDependencies):
            raise ConfigurationError("Rules require an integer priority and RuleDependencies.")
        existing = self._rules.get(rule.id)
        if existing is not None and type(existing[1]) is not type(rule):
            raise ConfigurationError(f"Cannot change the type of rule {rule.id!r}.")
        try:
            attributes = freeze_attributes(rule.attributes)
        except (TypeError, ValueError, RecursionError) as error:
            raise ConfigurationError(f"Invalid attributes for rule {rule.id!r}: {error}") from error
        dependencies = RuleDependencies(
            _names(rule.dependencies.required_features),
            _names(rule.dependencies.required_resources),
        )
        rule = replace(rule, attributes=attributes, dependencies=dependencies)
        _register(self._rules, rule.id, (rule_set, rule), override)

    def _ordered(self):
        return sorted(self._rules.values(), key=lambda entry: (-entry[1].priority, entry[1].id))

    def get_anchor_rules(self) -> tuple[AnchorRule, ...]:
        return tuple(rule for _, rule in self._ordered() if isinstance(rule, AnchorRule))

    def get_composition_rules(self) -> tuple[CompositionRule, ...]:
        return tuple(rule for _, rule in self._ordered() if isinstance(rule, CompositionRule))

    def _select(self, config):
        known_sets = {rule_set for rule_set, _ in self._rules.values()}
        unknown_sets = sorted(set(config.rule_sets) - known_sets)
        unknown_ids = sorted(
            (set(config.enabled_rule_ids or ()) | set(config.disabled_rule_ids))
            - self._rules.keys()
        )
        if unknown_sets or unknown_ids:
            raise ConfigurationError(f"Unknown rule sets {unknown_sets} or rule IDs {unknown_ids}.")
        return tuple(
            rule
            for rule_set, rule in self._ordered()
            if rule_set in config.rule_sets
            and rule.enabled
            and rule.id not in config.disabled_rule_ids
            and (config.enabled_rule_ids is None or rule.id in config.enabled_rule_ids)
        )


class RuntimeBuilder:
    def prepare(
        self,
        config: DetectionConfig,
        rules: RuleRegistry,
        features: FeatureRegistry,
        resources: ResourceRegistry,
    ) -> DetectionRuntime:
        config = DetectionConfigValidator().validate(config)
        selected = rules._select(config)
        providers = features.resolve(config.feature_sets)
        snapshot = resources.snapshot()
        keys = {key for provider in providers for key in provider.feature_keys}
        for provider in providers:
            missing = tuple(
                key for key in provider.required_resources if not snapshot.contains(key)
            )
            if missing:
                raise ConfigurationError(
                    f"Feature provider {provider.id!r} lacks resources {missing}."
                )
        active = []
        disabled = []
        for rule in selected:
            features_missing = tuple(
                key for key in rule.dependencies.required_features if key not in keys
            )
            resources_missing = tuple(
                key for key in rule.dependencies.required_resources if not snapshot.contains(key)
            )
            if not features_missing and not resources_missing:
                active.append(rule)
                continue
            if config.dependency_policy is DependencyPolicy.STRICT:
                raise ConfigurationError(
                    f"Rule {rule.id!r} lacks features {features_missing} or resources {resources_missing}."
                )
            disabled.append(
                DisabledRule(rule.id, features_missing, resources_missing, "missing_dependencies")
            )
        return DetectionRuntime(
            config,
            tuple(rule for rule in active if isinstance(rule, AnchorRule)),
            tuple(rule for rule in active if isinstance(rule, CompositionRule)),
            providers,
            snapshot,
            tuple(disabled),
        )
