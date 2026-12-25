"""Physical-address candidate rules."""

import re

from . import HORIZONTAL_SPACE as SPACE
from . import UKRAINIAN_UPPERCASE as _UK
from . import Reading

_NAME = rf"[{_UK}][а-щьюяєіїґ’ʼ'-]+(?:{SPACE}+[А-ЩЬЮЯЄІЇҐ][а-щьюяєіїґ’ʼ'-]+)?"
_ADDRESS = re.compile(
    rf"вул\.{SPACE}+(?P<street>{_NAME})"
    rf"(?:,{SPACE}*(?:буд\.{SPACE}*)?(?P<building>[0-9]{{1,4}})"
    rf"(?:[-‑](?P<letter>[{_UK}]))?(?:/(?P<part>[0-9]{{1,4}}))?"
    rf"(?:,{SPACE}*кв\.{SPACE}*(?P<flat>[0-9]{{1,4}}))?)?"
)
_BUILDING = re.compile(
    rf"буд\.{SPACE}*(?P<building>[0-9]{{1,4}})(?:[-‑](?P<letter>[{_UK}]))?"
    rf"(?:/(?P<part>[0-9]{{1,4}}))?(?:,{SPACE}*кв\.{SPACE}*(?P<flat>[0-9]{{1,4}}))?"
)
_ADDRESS_KEYS = ("street", "building", "letter", "part", "flat")


def read(surface: str) -> Reading | None:
    if match := _ADDRESS.fullmatch(surface) or _BUILDING.fullmatch(surface):
        parts = match.groupdict()
        return "ADDRESS", {"components": tuple(parts.get(key) for key in _ADDRESS_KEYS)}
    return None
