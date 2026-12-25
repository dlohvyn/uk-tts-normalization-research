"""Registry for caller-supplied G2P engine factories."""

from ..core.engines import LazyEngineRegistry
from .config import PhonemizationConfigError
from .contracts import G2PEngine, G2PEngineCapabilities


class G2PEngineRegistry(LazyEngineRegistry[G2PEngineCapabilities, G2PEngine]):
    def __init__(self) -> None:
        super().__init__(G2PEngineCapabilities, PhonemizationConfigError, label="G2P")


def default_g2p_registry() -> G2PEngineRegistry:
    """Provide a neutral identity adapter. Register linguistic methods explicitly."""
    from .engines.identity import IdentityEngine

    registry = G2PEngineRegistry()
    registry.register(IdentityEngine.engine_id, IdentityEngine)
    return registry
