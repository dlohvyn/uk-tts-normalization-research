"""Source-bound telephone fields for contact numbers and dial strings."""

import re

from . import HORIZONTAL_SPACE as SPACE

_CUE = re.compile(
    rf"\b(?:телефон(?:і|у|ом)?|тел\.|номер{SPACE}+абонента|зателефонуйте)"
    rf"(?:{SPACE}+(?:для{SPACE}+(?:тесту|зв’язку)|підтримки|записано{SPACE}+як|має{SPACE}+вигляд))?"
    rf"[»”\"]?{SPACE}*[:—–-]?{SPACE}*$",
    re.IGNORECASE,
)
_BODY = (
    rf"(?:\+?[0-9]+|(?:\+[0-9]+{SPACE}*)?\([0-9]{{2,5}}\){SPACE}*[0-9]+)"
    rf"(?:[-‐‑–. \t\u00a0\u202f][0-9]+)*"
)
_CONTACT = re.compile(
    rf"(?P<body>{_BODY})(?:(?:{SPACE}+(?:доб|дод|ext)\.?{SPACE}*|x)(?P<ext>[0-9]{{1,6}}))?",
    re.IGNORECASE,
)
_URI = re.compile(r"tel:(?P<body>\+[0-9]+(?:-[0-9]+)*)(?:;ext=(?P<ext>[0-9]{1,6}))?", re.IGNORECASE)


def read(surface: str, prefix: str) -> dict | None:
    uri = _URI.fullmatch(surface)
    match = uri or _CONTACT.fullmatch(surface)
    if match is None:
        return None
    body = match["body"]
    sequence = "".join(re.findall(r"[0-9]", body))
    international = body.startswith("+")
    extension = match["ext"] or ""
    cue = _CUE.search(prefix) is not None
    if international:
        if not (
            7 <= len(sequence) <= 15
            and sequence[0] != "0"
            and (uri or extension or cue or len(body) > len(sequence) + 1)
        ):
            return None
    elif not (
        2 <= len(sequence) <= 15
        and (cue or extension or (body.startswith("(") and len(sequence) >= 7))
        and (not body.count(".") or body.count(".") >= 2)
    ):
        return None
    attrs = {"digits": sequence}
    if not international:
        attrs["international"] = False
    if extension:
        attrs["extension"] = extension
    return attrs
