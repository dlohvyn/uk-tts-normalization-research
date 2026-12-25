"""Bounded component routing after DATE and localized numeric recognition.

Keep the raw classifier result unchanged for inspection. Only the internal
verbalizer input is prepared. No search/replacement in raw document text.
"""
import re
from functools import lru_cache
import pynini
from pynini.lib import rewrite

from .graph_utils import cached_graph
from .taggers.date_extended import LOCALES, date_format_graph

ISO = re.compile(r"([1-9][0-9]{3})-([0-9]{2})-([0-9]{2})")
# Match the existing serialization's complete tokens, including optional
# punctuation fields. A plain value can contain literal quotes; it is never
# interpreted as a date field. The existing tag format is not general JSON.
TOKEN = re.compile(
    r'tokens \{ (?:name: "(?P<plain>.*?)"|'
    r'(?:prefix: "[^"]+" )?(?P<kind>[a-z]+) \{ '
    r'(?P<field>[a-z_]+): "(?P<value>[^"]+)" \}'
    r'(?: suffix: "[^"]+")?) \}', re.DOTALL
)


def canonical_iso(raw):
    match = ISO.fullmatch(raw)
    if not match:
        return raw
    year, month, day = match.groups()
    return f"{day}.{month}.{year}"


def resolve_format_locale(value):
    if value is not None and value not in LOCALES:
        raise ValueError("Unsupported date format locale")
    return value


@lru_cache(maxsize=6)
def _explicit_graph(locale, cache_dir):
    return cached_graph(cache_dir, "date_explicit_" + locale.replace("-", "_"), False,
                        lambda: date_format_graph(locale))


def read_routed_date(raw, *, format_locale="uk-UA", cache_dir=None):
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    resolve_format_locale(format_locale)
    if format_locale is None:
        raise ValueError("Explicit DATE requires a format locale")
    from .sentence_candidates import _cache_path
    canonical = canonical_iso(raw)
    # Dotted canonical ISO input is always interpreted DMY, independently
    # of the requested input locale. Calendar validity stays in the WFST.
    locale = "uk-UA" if canonical != raw else format_locale
    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(canonical)),
                                   _explicit_graph(locale, _cache_path(cache_dir)))


def prepare_date_tags(tagged, *, format_locale=None, cache_dir=None):
    """Route selected DATE and localized numeric fields without changing token boundaries."""
    if ' localized: "' not in tagged and not re.search(r'date \{ value: "[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}"', tagged):
        return tagged
    pos, parts = 0, []
    while pos < len(tagged):
        match = TOKEN.match(tagged, pos)
        if match is None:
            raise ValueError("Cannot safely route malformed sentence token serialization")
        text = match.group(0)
        kind = match.group("kind")
        if kind in ("date", "cardinal", "decimal", "ordinal"):
            raw = match.group("value")
            field = match.group("field")
            a, b = match.span("value")
            a, b = a - pos, b - pos
            if field == "localized":
                if format_locale is None:
                    raise ValueError("Localized numeric/date field requires explicit format locale")
                if kind == "date":
                    spoken = read_routed_date(raw, format_locale=format_locale, cache_dir=cache_dir)
                    target_field = "prepared"
                elif kind == "ordinal":
                    from .taggers.number_formats import read_number
                    spoken = read_number(raw, kind="ordinal", format_locale=format_locale)
                    target_field = "prepared"
                else:
                    from .taggers.number_formats import canonicalize_localized_number
                    spoken = canonicalize_localized_number(raw, kind, format_locale)
                    target_field = "integer" if kind == "cardinal" else "value"
                if '"' in spoken:
                    raise ValueError("Invalid prepared numeric/date output")
                f, g = match.span("field")
                text = text[:f-pos] + target_field + text[g-pos:a] + spoken + text[b:]
            elif kind == "date" and field == "value":
                text = text[:a] + canonical_iso(raw) + text[b:]
        parts.append(text)
        pos = match.end()
        if pos < len(tagged):
            if tagged[pos] != " ":
                raise ValueError("Unexpected token separator")
            parts.append(" ")
            pos += 1
    return "".join(parts)
