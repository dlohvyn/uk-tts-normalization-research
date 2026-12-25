"""Experimental runtime contracts; not new dataset annotation fields."""
from dataclasses import dataclass
import re

# Classifier serialization contract, not a general-purpose NeMo parser.
_TOKEN = re.compile(
    r'tokens \{ (?:name: "(?P<plain>.*?)"|'
    r'(?:prefix: "(?P<prefix>[^"]+)" )?(?P<kind>[a-z]+) \{ '
    r'(?P<field>[a-z_]+): "(?P<value>[^"]+)" \}'
    r'(?: suffix: "(?P<suffix>[^"]+)")?) \}', re.DOTALL
)


@dataclass(frozen=True)
class Token:
    kind: str | None
    field: str
    value: str
    prefix: str = ""
    suffix: str = ""

    @property
    def surface(self):
        return self.prefix + self.value + self.suffix


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    surface: str
    semiotic_class: str | None
    status: str
    field: str
    prefix: str = ""
    suffix: str = ""
    format_locale: str | None = None


def parse_tokens(tagged):
    """Fail closed for unsupported serialization; never guess source offsets."""
    pos, tokens = 0, []
    while pos < len(tagged):
        m = _TOKEN.match(tagged, pos)
        if m is None:
            raise ValueError("Unsupported classifier token serialization")
        if m.group("kind") is None:
            token = Token(None, "name", m.group("plain"))
        else:
            token = Token(m.group("kind"), m.group("field"), m.group("value"),
                          m.group("prefix") or "", m.group("suffix") or "")
        tokens.append(token)
        pos = m.end()
        if pos < len(tagged):
            if tagged[pos] != " " or pos + 1 == len(tagged):
                raise ValueError("Invalid classifier token separator")
            pos += 1
    return tuple(tokens)


def align_tokens(raw, tokens, *, format_locale=None):
    """Recover Python code-point offsets by monotone exact source matching.

    The final abbreviation dot may be both consumed by the lexical span
    and copied into a suffix by the existing classifier. Do not count it twice.
    Unclassified/protected name tokens deliberately have no semiotic class.
    """
    pos, spans = 0, []
    for i, token in enumerate(tokens):
        while pos < len(raw) and raw[pos].isspace():
            pos += 1
        surface = token.surface
        if (i == len(tokens) - 1 and token.kind == "abbreviation" and
                token.value.endswith(".") and token.suffix == "." and
                not raw.startswith(surface, pos)):
            surface = token.prefix + token.value
        if not surface or not raw.startswith(surface, pos):
            raise ValueError("Classifier surface cannot be aligned to original source")
        start = pos + len(token.prefix)
        end = start + len(token.value)
        spans.append(Span(start, end, raw[start:end],
                          token.kind.upper() if token.kind else None,
                          "classified" if token.kind else "unclassified",
                          token.field, token.prefix, token.suffix, format_locale))
        pos += len(surface)
    if raw[pos:].strip():
        raise ValueError("Unconsumed source text after classifier alignment")
    return tuple(spans)


@dataclass(frozen=True)
class SurfaceComponent:
    """Observed lexical evidence, not an inferred semantic role."""
    start: int
    end: int
    surface: str
    kind: str


def surface_components(span: Span):
    """Lossless partition of a span into digit, letter, space and other runs.

    Offsets are absolute Python code-point offsets. Digit strings retain
    leading zeros and written precision. Do not infer VALUE/UNIT/DATE roles.
    """
    if span.end - span.start != len(span.surface) or span.start < 0:
        raise ValueError("Inconsistent span coordinates")

    def kind(char):
        if "0" <= char <= "9":
            return "ASCII_DIGITS"
        if char.isalpha():
            return "LETTERS"
        if char.isspace():
            return "SPACE"
        return "OTHER"

    components = []
    i = 0
    while i < len(span.surface):
        label = kind(span.surface[i])
        j = i + 1
        while j < len(span.surface) and kind(span.surface[j]) == label:
            j += 1
        components.append(SurfaceComponent(span.start + i, span.start + j,
                                           span.surface[i:j], label))
        i = j
    return tuple(components)
