"""Exact structured reading schemas and precedence."""

from . import Reading, address, literals, mathematics, quantities, technical, temporal

STRUCTURED_FIELDS = {
    "ABBREVIATION": {"abbreviation": str},
    "ADDRESS": {"components": tuple},
    "DATE": {"year": int, "month": int, "day": int},
    "DURATION": {"parts": tuple},
    "ELECTRONIC": {"kind": str, "value": str},
    "FRACTION": {"numerator": int, "denominator": int},
    "IDENTIFIER": {"code": str},
    "LETTERS": {"letters": str},
    "MATH": {"operands": tuple, "operators": tuple},
    "MONEY": {"currency": str, "major": int, "minor": int},
    "ORDINAL": {"value": int, "ending": str},
    "TELEPHONE": {"digits": str, "international": bool, "extension": str},
    "TIME": {"hour": int, "minute": int},
    "VERBATIM": {"symbols": str},
}


def structured_reading(surface: str, prefix: str, suffix: str) -> Reading | None:
    """Interpret a complete candidate in the established reading order."""
    if reading := temporal.read(surface, prefix):
        return reading
    # A malformed calendar spelling must not become subtraction.
    if temporal.date_notation(surface):
        return None
    if reading := quantities.read(surface) or address.read(surface):
        return reading
    if reading := technical.read(surface, prefix, suffix):
        return reading
    if technical.ipv4_notation(surface):
        return None
    return mathematics.read(surface, prefix) or literals.read(surface, prefix, suffix)
