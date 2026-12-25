"""Execution strategies; order is distinct from recognition and protection."""
from enum import Enum


class ExecutionStrategy(str, Enum):
    SCANNER_FIRST = 'scanner_first'
    SEQUENTIAL = 'sequential'
    PRIORITY = 'priority'
    CANDIDATE = 'candidate'
