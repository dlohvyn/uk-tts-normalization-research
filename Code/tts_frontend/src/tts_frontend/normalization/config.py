"""Explicit normalization policies. Engine-specific options are validated by the engine."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

from ..core.languages import language_tag


@dataclass(frozen=True, slots=True)
class NormalizationConfig:
    engine: str = "identity"
    default_language: str = "uk"
    profile: str = "natural_tts"
    granularity: Literal["sentence", "segment", "document"] = "segment"
    unsupported_language_policy: Literal["strict", "passthrough"] = "strict"
    unsupported_required_annotation_policy: Literal["strict", "passthrough"] = "strict"
    unsupported_advisory_annotation_policy: Literal["warn", "strict"] = "warn"
    allow_unvalidated_profile: bool = False
    allow_unvalidated_mixed: bool = False
    require_output_annotations: bool = False
    on_engine_error: Literal["strict", "passthrough"] = "strict"
    engine_options: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("engine", "profile"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a nonempty string.")
        language_tag(self.default_language)
        for name in (
            "unsupported_language_policy",
            "unsupported_required_annotation_policy",
            "on_engine_error",
        ):
            if getattr(self, name) not in ("strict", "passthrough"):
                raise ValueError(f"Invalid {name}.")
        if self.unsupported_advisory_annotation_policy not in ("warn", "strict"):
            raise ValueError("Invalid unsupported_advisory_annotation_policy.")
        if self.granularity not in ("sentence", "segment", "document"):
            raise ValueError("Invalid normalization granularity.")
        for name in (
            "allow_unvalidated_profile",
            "allow_unvalidated_mixed",
            "require_output_annotations",
        ):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be a boolean.")
        if not isinstance(self.engine_options, Mapping) or any(
            not isinstance(key, str) for key in self.engine_options
        ):
            raise TypeError("engine_options must be a mapping with string keys.")
        object.__setattr__(self, "engine_options", MappingProxyType(dict(self.engine_options)))
