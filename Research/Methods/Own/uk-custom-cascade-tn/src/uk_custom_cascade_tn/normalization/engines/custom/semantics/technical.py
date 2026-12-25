"""Telephone, electronic and identifier candidate rules."""

import re
from ipaddress import IPv4Address, IPv6Address

from . import HORIZONTAL_SPACE as SPACE
from . import UKRAINIAN_UPPERCASE as _UK
from . import Reading, telephone

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = rf"(?:{_LABEL}\.)+(?:com|org|net|ua|gov|edu|info)"
_DOMAIN = re.compile(_HOST, re.IGNORECASE | re.ASCII)
_EMAIL = re.compile(rf"[a-z0-9]+(?:[._+-][a-z0-9]+)*@{_HOST}", re.IGNORECASE | re.ASCII)
_IPV4 = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){3}")
_IPV6 = re.compile(r"(?=.*[0-9a-f])[0-9a-f:]*:[0-9a-f:]*", re.IGNORECASE | re.ASCII)
_URL = re.compile(
    rf"https?://{_HOST}(?::(?P<port>[0-9]{{1,5}}))?"
    r"(?:[/?#](?:[A-Za-z0-9._~!$&'()*+,;=:@/?#-]|%[0-9A-Fa-f]{2})*)?",
    re.IGNORECASE | re.ASCII,
)
_NUMBERED = re.compile(rf"№{SPACE}*([0-9]{{1,12}}(?:[/-][0-9]{{1,12}}){{0,3}})")
_CODE = re.compile(rf"(?:[A-Z]{{1,5}}|[{_UK}]{{1,5}})[-‑][0-9]{{1,12}}")
_VERSION = re.compile(r"[vV][0-9]{1,4}(?:\.[0-9]{1,4}){1,4}")


def ipv4_notation(surface: str) -> bool:
    return _IPV4.fullmatch(surface) is not None


def read(surface: str, prefix: str, suffix: str) -> Reading | None:
    if _IPV4.fullmatch(surface):
        try:
            IPv4Address(surface)
        except ValueError:
            pass
        else:
            return "ELECTRONIC", {"kind": "ipv4", "value": surface}
    if _IPV6.fullmatch(surface):
        try:
            IPv6Address(surface)
        except ValueError:
            pass
        else:
            return "ELECTRONIC", {"kind": "ipv6", "value": surface}
    if phone := telephone.read(surface, prefix):
        return "TELEPHONE", phone
    if (
        len(surface) <= 2048
        and (url := _URL.fullmatch(surface))
        and (not url["port"] or 1 <= int(url["port"]) <= 65535)
        # Leave a clipped URL intact if the graph could not cover its tail.
        and not suffix.startswith(("%", "/", "#"))
        and re.match(r"[.:?]\w|[\w@]", suffix) is None
    ):
        return "ELECTRONIC", {"kind": "url", "value": surface}
    if len(surface) <= 254 and (_DOMAIN.fullmatch(surface) or _EMAIL.fullmatch(surface)):
        return "ELECTRONIC", {"kind": "email" if "@" in surface else "domain", "value": surface}
    if match := _NUMBERED.fullmatch(surface):
        return "IDENTIFIER", {"code": "№" + match[1]}
    if _CODE.fullmatch(surface) or _VERSION.fullmatch(surface):
        return "IDENTIFIER", {"code": surface}
    return None
