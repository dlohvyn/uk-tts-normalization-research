"""Engine-independent configuration for routing and stress."""

from dataclasses import dataclass, field
from typing import Literal

from ..core.languages import language_tag


class PhonemizationConfigError(ValueError):
    """Invalid phonemization configuration."""


@dataclass(frozen=True, slots=True)
class PhonemizationConfig:
    enabled: bool = True
    default_language: str = "uk"
    engine: str = "identity"
    stress_policy: Literal["preserve", "engine_native", "require"] = "preserve"
    unsupported_language_policy: Literal[
        "passthrough", "strict", "alternate_engine", "backend_native"
    ] = "passthrough"
    stale_annotations_policy: Literal["warn_drop_optional", "strict"] = "warn_drop_optional"
    language_engines: dict[str, str] = field(default_factory=dict)
    alternate_engines: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool:
            raise PhonemizationConfigError("Invalid enabled flag.")
        if language_tag(self.default_language) in {"und", "zxx", "mul"}:
            raise PhonemizationConfigError("default_language must identify a language.")
        if not isinstance(self.engine, str) or not self.engine.strip():
            raise PhonemizationConfigError("engine must be a nonempty ID.")
        for name in ("language_engines", "alternate_engines"):
            routes = getattr(self, name)
            if not isinstance(routes, dict):
                raise PhonemizationConfigError(f"{name} must be a language-to-engine dictionary.")
            canonical = {}
            for tag, engine in routes.items():
                key = language_tag(tag)
                if (
                    key in {"und", "zxx", "mul"}
                    or key in canonical
                    or not isinstance(engine, str)
                    or not engine.strip()
                    or engine == "auto"
                ):
                    raise PhonemizationConfigError(f"Invalid route {tag!r} → {engine!r}.")
                canonical[key] = engine
            object.__setattr__(self, name, canonical)
        if self.stress_policy not in ("preserve", "engine_native", "require"):
            raise PhonemizationConfigError("Invalid stress_policy.")
        if self.unsupported_language_policy not in (
            "passthrough",
            "strict",
            "alternate_engine",
            "backend_native",
        ):
            raise PhonemizationConfigError("Invalid unsupported_language_policy.")
        if self.stale_annotations_policy not in ("warn_drop_optional", "strict"):
            raise PhonemizationConfigError("Invalid stale_annotations_policy.")
