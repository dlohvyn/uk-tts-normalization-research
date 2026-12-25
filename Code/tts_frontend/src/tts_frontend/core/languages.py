"""Basic BCP 47 language tag validation shared by frontend tools."""

import re

_LANGUAGE_TAG = re.compile(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*")


def language_tag(value: object) -> str:
    """Accept the basic BCP 47 tag shape and canonicalize for lookup."""
    if not isinstance(value, str) or not _LANGUAGE_TAG.fullmatch(value):
        raise ValueError(f"Invalid language tag: {value!r}")
    return value.lower()
