"""Engine-independent policies for lexical stress marking."""

from dataclasses import dataclass
from typing import Literal

from ..core.languages import language_tag


class StressConfigError(ValueError):
    """Invalid stress engine or policy selection."""


@dataclass(frozen=True, slots=True)
class StressMarkingConfig:
    engine: str = "identity"
    default_language: str = "uk"
    unsupported_language_policy: Literal["passthrough", "strict"] = "passthrough"
    missing_language_annotations_policy: Literal["conservative", "strict"] = "conservative"

    def __post_init__(self) -> None:
        if not isinstance(self.engine, str) or not self.engine.strip():
            raise StressConfigError("engine must be a nonempty string.")
        language_tag(self.default_language)
        if self.unsupported_language_policy not in ("passthrough", "strict"):
            raise StressConfigError("Invalid unsupported_language_policy.")
        if self.missing_language_annotations_policy not in ("conservative", "strict"):
            raise StressConfigError("Invalid missing_language_annotations_policy.")
