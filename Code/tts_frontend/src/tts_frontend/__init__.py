"""Configurable text preprocessing for Ukrainian TTS."""

from .core import Processor, TextDocument
from .core.annotation_policy import AnnotationCompatibilityError, AnnotationPolicy, AnnotationRule
from .core.annotations import Annotation, annotation_snapshot_id
from .pipeline import Pipeline

__all__ = [
    "Annotation",
    "AnnotationCompatibilityError",
    "AnnotationPolicy",
    "AnnotationRule",
    "Pipeline",
    "Processor",
    "TextDocument",
    "annotation_snapshot_id",
]
