"""Text analysis components and interchange contracts."""

from .config import AnalysisConfig
from .contracts import LanguageDetector, LanguageResolver, SentenceSegmenter
from .language import ContextLanguageResolver
from .processor import TextAnalyzer
from .segmentation import RuleSentenceSegmenter

__all__ = [
    "AnalysisConfig",
    "ContextLanguageResolver",
    "LanguageDetector",
    "LanguageResolver",
    "RuleSentenceSegmenter",
    "SentenceSegmenter",
    "TextAnalyzer",
]
