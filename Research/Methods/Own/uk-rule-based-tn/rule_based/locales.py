"""Input notation only; output language is always Ukrainian."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Locale:
    decimal: str
    grouping: tuple[str, ...]

LOCALES = {
    'uk-UA': Locale(',', (' ', '\u00a0', '\u202f')),
    'en-GB': Locale('.', (',',)),
    'en-US': Locale('.', (',',)),
}
