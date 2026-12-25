"""Standalone TN API and its optional pipeline adapter."""

from .config import NormalizationConfig
from .contracts import (
    EngineCapabilities,
    EngineFailure,
    NormalizationCompatibilityError,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
    ProcessingWarning,
    SourceReference,
    TNEngine,
)
from .processor import NormalizationPipelineError, TextNormalizer
from .registry import EngineRegistry, default_registry
from .tool import TextNormalizationTool

__all__ = [
    "EngineCapabilities",
    "EngineFailure",
    "EngineRegistry",
    "NormalizationCompatibilityError",
    "NormalizationConfig",
    "NormalizationConfigError",
    "NormalizationInput",
    "NormalizationPipelineError",
    "NormalizationResult",
    "ProcessingWarning",
    "SourceReference",
    "TNEngine",
    "TextNormalizationTool",
    "TextNormalizer",
    "default_registry",
]
