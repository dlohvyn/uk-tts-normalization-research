"""Shared Ukrainian context cues for explicit letter labels."""

import re

_LETTER = r"[A-ZА-ЩЬЮЯЄІЇҐ]"
_SPELLING_CUE = re.compile(
    rf"\b(?:літер(?:а|у|и|ою|ами)|позначення|послідовність|мітка|варіант|секцію|пункту)"
    rf"(?:[ \t]+(?:окремо|має[ \t]+змішаний[ \t]+регістр))?[ \t]*[:—–-]?[ \t]+"
    rf"(?:{_LETTER}(?:[ \t]*,[ \t]*|[ \t]+(?:і|й|та)[ \t]+))*$",
    re.IGNORECASE,
)
_LABEL = re.compile(r"(?:[A-Za-z]{1,5}|[А-ЩЬЮЯЄІЇҐа-щьюяєіїґ]{1,5})")


def explicit_letter_label(surface: str, prefix: str) -> bool:
    return (
        (len(surface) == 1 or surface.isupper())
        and _LABEL.fullmatch(surface) is not None
        and _SPELLING_CUE.search(prefix) is not None
    )
