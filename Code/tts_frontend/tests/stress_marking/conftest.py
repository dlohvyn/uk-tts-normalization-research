"""Test-only configurable stress engine."""

import pytest

from tts_frontend.stress import (
    StressEngineCapabilities,
    StressMarkingResult,
    StressMarkingTool,
    default_stress_registry,
)


@pytest.fixture
def mock_tool():
    def make_tool(output, *, max_length=None):
        class MockEngine:
            engine_id = "mock"
            capabilities = StressEngineCapabilities(
                "test", frozenset({"uk"}), max_input_length=max_length
            )

            def mark(self, data, config):
                return StressMarkingResult(data.text, output, self.engine_id, "success")

        registry = default_stress_registry()
        registry.register("mock", MockEngine)
        return StressMarkingTool(registry)

    return make_tool
