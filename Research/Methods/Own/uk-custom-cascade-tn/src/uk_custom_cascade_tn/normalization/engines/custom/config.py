"""Resolve the effective options for the cascade components."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Literal

from ...contracts import NormalizationConfigError
from ...span_detection.contracts import ConfigurationError, DetectionConfig
from ...span_detection.registry import DetectionConfigValidator
from .classification import SpanClassifier
from .classification.rule_based import RuleBasedSpanClassifier
from .detection import DetectionAdapter, SpanDetector
from .reconstruction import SequentialTextReconstructor, TextReconstructor
from .selection import SpanSelector
from .selection.interval import IntervalSpanSelector, SelectionWeights
from .verbalization import SpanVerbalizer
from .verbalization.rule_based import NaturalTTSVerbalizer

type Stage = Literal["detection", "classification", "selection", "verbalization", "reconstruction"]
STAGES: tuple[Stage, ...] = (
    "detection",
    "classification",
    "selection",
    "verbalization",
    "reconstruction",
)


def _natural_tts_selection() -> IntervalSpanSelector:
    # Reward covering numeric separators so adjacent fragments do not strand punctuation.
    return IntervalSpanSelector(weights=SelectionWeights(gamma=6))


@dataclass(frozen=True, slots=True)
class TNComponents:
    reconstruction: TextReconstructor = field(default_factory=SequentialTextReconstructor)
    detection: SpanDetector = field(default_factory=DetectionAdapter, kw_only=True)
    classification: SpanClassifier = field(default_factory=RuleBasedSpanClassifier, kw_only=True)
    selection: SpanSelector = field(default_factory=_natural_tts_selection, kw_only=True)
    verbalization: SpanVerbalizer = field(default_factory=NaturalTTSVerbalizer, kw_only=True)

    def __post_init__(self) -> None:
        methods = ("detect_bound", "classify", "select", "verbalize", "reconstruct")
        for stage, method in zip(STAGES, methods, strict=True):
            component = getattr(self, stage)
            if not callable(getattr(component, method, None)) or any(
                not isinstance(value, str) or not value.strip()
                for value in (
                    getattr(component, "method_id", None),
                    getattr(component, "version", None),
                )
            ):
                raise NormalizationConfigError(f"Invalid injected {stage} component.")
        for component in (self.classification, self.selection, self.verbalization):
            if type(getattr(component, "requires_graph", None)) is not bool:
                raise NormalizationConfigError("Graph consumers must declare requires_graph.")


@dataclass(frozen=True, slots=True)
class CustomTNConfig:
    detection: DetectionConfig
    selection: SpanSelector
    reconstruction: TextReconstructor
    failure_policy: Literal["fail_fast", "best_effort"]
    diagnostics_level: Literal["basic", "debug", "trace"]

    @classmethod
    def resolve(cls, options: Mapping[str, object], components: TNComponents) -> CustomTNConfig:
        _check_keys(options, {*STAGES, "failure_policy", "diagnostics_level"})
        failure = options.get("failure_policy", "fail_fast")
        level = options.get("diagnostics_level", "basic")
        if failure not in ("fail_fast", "best_effort"):
            raise NormalizationConfigError("Unknown Custom TN failure_policy.")
        if level not in ("basic", "debug", "trace"):
            raise NormalizationConfigError("Unknown Custom TN diagnostics_level.")
        defaults = DetectionConfig()
        selector = components.selection
        reconstructor = components.reconstruction
        for stage in STAGES:
            local = options.get(stage, {})
            keys = {"method"}
            if stage == "detection":
                keys.update(("hard_boundary_chars", "max_agenda_steps"))
            if stage == "selection" and isinstance(selector, IntervalSpanSelector):
                _check_keys(local, keys | {"mode"})
                method = local.get("method", selector.method_id)
                mode = local.get("mode", selector.mode)
                if (method, mode) != (selector.method_id, selector.mode):
                    selector = replace(selector, method_id=method, mode=mode)
                continue
            if stage == "reconstruction" and isinstance(reconstructor, SequentialTextReconstructor):
                keys.add("invalid_replacement_policy")
                _check_keys(local, keys)
                policy = local.get(
                    "invalid_replacement_policy", reconstructor.invalid_replacement_policy
                )
                if policy != reconstructor.invalid_replacement_policy:
                    reconstructor = replace(reconstructor, invalid_replacement_policy=policy)
            _check_keys(local, keys)
            method = getattr(components, stage).method_id
            if local.get("method", method) != method:
                raise NormalizationConfigError(
                    f"No injected {stage} method matches the configuration."
                )
            if stage == "detection":
                try:
                    detection = DetectionConfigValidator().validate(
                        DetectionConfig(
                            hard_boundary_chars=local.get(
                                "hard_boundary_chars", defaults.hard_boundary_chars
                            ),
                            max_agenda_steps=local.get(
                                "max_agenda_steps", defaults.max_agenda_steps
                            ),
                        )
                    )
                except ConfigurationError as error:
                    raise NormalizationConfigError(str(error)) from error
        return cls(detection, selector, reconstructor, failure, level)


def _check_keys(options: object, keys: set[str]) -> None:
    if not isinstance(options, Mapping) or any(key not in keys for key in options):
        raise NormalizationConfigError(
            f"Expected Custom TN options from {', '.join(sorted(keys))}."
        )
