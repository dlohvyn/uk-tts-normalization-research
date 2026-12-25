"""Shared data models and component interfaces."""

from .models import TextDocument
from .protocols import Processor

__all__ = ["Processor", "TextDocument"]
