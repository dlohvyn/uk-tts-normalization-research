"""Shared exact surface parsing for Classification and Verbalization."""

HORIZONTAL_SPACE = r"[ \t\u00a0\u202f]"
UKRAINIAN_UPPERCASE = "АБВГҐДЕЄЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯ"

type Reading = tuple[str, dict]
