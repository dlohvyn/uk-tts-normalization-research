"""Ukrainian street, building, and apartment readings."""

from collections.abc import Mapping

from .numbers import cardinal
from .technical import UK_NAMES


def address(attrs: Mapping, surface: str) -> str:
    street, building, letter, part, flat = attrs["components"]
    words = ["вулиця " + " ".join(street.split())] if street else []
    if building:
        name = "будинок " if "буд." in surface else ""
        name += cardinal(int(building), "nominative")
        if letter:
            name += " " + UK_NAMES[letter]
        if part:
            name += " скісна риска " + cardinal(int(part), "nominative")
        words.append(name)
    if flat:
        words.append("квартира " + cardinal(int(flat), "nominative"))
    return ", ".join(words)
