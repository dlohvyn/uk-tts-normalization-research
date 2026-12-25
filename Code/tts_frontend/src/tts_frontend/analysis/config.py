"""P0 policies for structure, language evidence and route recommendations."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from ..core.languages import language_tag

STAGES = ("normalization", "stress_marking", "phonemization")


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    line_break_policy: str = "soft_wrap"
    default_context_language: str = "uk"
    minimum_score: float = 0.10
    minimum_margin: float = 0.06
    context_window_words: int = 12
    unsupported_language_policy: str = "passthrough"
    capabilities: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.line_break_policy not in {"soft_wrap", "preserve"}:
            raise ValueError("line_break_policy must be soft_wrap or preserve.")
        if self.unsupported_language_policy not in {
            "passthrough",
            "backend_native",
            "host_language",
            "strict",
        }:
            raise ValueError("Unknown unsupported_language_policy.")
        language_tag(self.default_context_language)
        if not 0 <= self.minimum_score <= 1 or not 0 <= self.minimum_margin <= 1:
            raise ValueError("Language score and margin thresholds must be in [0, 1].")
        if type(self.context_window_words) is not int or self.context_window_words < 2:
            raise ValueError("context_window_words must be an integer of at least 2.")
        for code, capabilities in self.capabilities.items():
            language_tag(code)
            if not set(capabilities) <= {*STAGES, "backend_native"}:
                raise ValueError(f"Unknown capabilities for {code!r}.")
