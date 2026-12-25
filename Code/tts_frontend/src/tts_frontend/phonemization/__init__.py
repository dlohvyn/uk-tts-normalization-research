"""Standalone and pipeline Stage 05 phonemization APIs."""

from .config import PhonemizationConfig, PhonemizationConfigError
from .contracts import (
    G2PEngine,
    G2PEngineCapabilities,
    G2PEngineError,
    PhonemizationInput,
    PhonemizationResult,
    PhoneticUnit,
)
from .processor import Phonemizer
from .registry import G2PEngineRegistry, default_g2p_registry
from .tool import PhonemizationTool

__all__ = [
    "G2PEngine",
    "G2PEngineCapabilities",
    "G2PEngineError",
    "G2PEngineRegistry",
    "PhonemizationConfig",
    "PhonemizationConfigError",
    "PhonemizationInput",
    "PhonemizationResult",
    "PhonemizationTool",
    "Phonemizer",
    "PhoneticUnit",
    "default_g2p_registry",
]
