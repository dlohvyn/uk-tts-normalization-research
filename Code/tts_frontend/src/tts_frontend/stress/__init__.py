"""Standalone lexical stress marking and the Stage 04 pipeline adapter."""

from ..core.annotations import ProcessingWarning, SourceReference
from .config import StressConfigError, StressMarkingConfig
from .contracts import (
    ACUTE,
    StressEngine,
    StressEngineCapabilities,
    StressMarkingInput,
    StressMarkingResult,
)
from .processor import StressMarker
from .registry import StressEngineRegistry, default_stress_registry
from .tool import StressMarkingTool

__all__ = [
    "ACUTE",
    "ProcessingWarning",
    "SourceReference",
    "StressConfigError",
    "StressEngine",
    "StressEngineCapabilities",
    "StressEngineRegistry",
    "StressMarker",
    "StressMarkingConfig",
    "StressMarkingInput",
    "StressMarkingResult",
    "StressMarkingTool",
    "default_stress_registry",
]
