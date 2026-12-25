"""Explicit stress-marking control that preserves input."""

from ..config import StressMarkingConfig
from ..contracts import StressEngineCapabilities, StressMarkingInput, StressMarkingResult


class IdentityStressEngine:
    engine_id = "identity"
    capabilities = StressEngineCapabilities(
        version="1",
        languages=frozenset({"*"}),
        mixed_language=True,
        preserves_existing=True,
        deterministic=True,
    )

    def mark(
        self, input_data: StressMarkingInput, config: StressMarkingConfig
    ) -> StressMarkingResult:
        return StressMarkingResult(input_data.text, input_data.text, self.engine_id, "skipped")
