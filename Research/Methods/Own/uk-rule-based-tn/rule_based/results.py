"""Original-coordinate normalization results shared by execution strategies."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Trace:
    start: int
    end: int
    original: str
    replacement: str
    rule_id: str | None
    status: str
    reason: str | None = None
    attributes: dict | None = None

@dataclass(frozen=True)
class Result:
    text: str
    trace: tuple[Trace, ...]

