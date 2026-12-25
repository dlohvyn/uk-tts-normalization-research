"""Registry for caller-supplied normalization engine factories."""

from ..core.engines import LazyEngineRegistry
from .contracts import EngineCapabilities, NormalizationConfigError, TNEngine


class EngineRegistry(LazyEngineRegistry[EngineCapabilities, TNEngine]):
    def __init__(self) -> None:
        super().__init__(EngineCapabilities, NormalizationConfigError, label="normalization")


def default_registry() -> EngineRegistry:
    """Provide a neutral identity adapter. Register linguistic methods explicitly."""
    from .engines.identity import IdentityEngine

    registry = EngineRegistry()
    registry.register(IdentityEngine.engine_id, IdentityEngine)
    return registry
