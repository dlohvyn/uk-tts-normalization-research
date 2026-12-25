"""Registry for caller-supplied stress engine factories."""

from ..core.engines import LazyEngineRegistry
from .config import StressConfigError
from .contracts import StressEngine, StressEngineCapabilities


class StressEngineRegistry(LazyEngineRegistry[StressEngineCapabilities, StressEngine]):
    def __init__(self) -> None:
        super().__init__(StressEngineCapabilities, StressConfigError, label="stress marking")


def default_stress_registry() -> StressEngineRegistry:
    """Provide a neutral identity adapter. Register linguistic methods explicitly."""
    from .engines.identity import IdentityStressEngine

    registry = StressEngineRegistry()
    registry.register(IdentityStressEngine.engine_id, IdentityStressEngine)
    return registry
