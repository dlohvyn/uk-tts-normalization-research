"""Original-source protection for contextual modes.

Detection is intentionally conservative and opt-in. No Extension
verbalization, no placeholder substitution and no all-digit shape guard.
"""
from dataclasses import dataclass
import re
from collections.abc import Mapping

from nemo_text_processing.text_normalization.uk.contextual_selection import Decision
from nemo_text_processing.text_normalization.uk.reconstruction import reconstruct


@dataclass(frozen=True)
class ProtectedSpan:
    start: int
    end: int
    surface: str
    reason: str = "caller_lock"
    source: str = "caller"
    semantic_class: str | None = None


def validate_locks(text, locks):
    result=[]
    for item in locks:
        if isinstance(item, Mapping):
            if set(item)-{"start","end","surface","reason"}:
                raise ValueError("Unknown caller lock fields")
            try:
                item=ProtectedSpan(**item)
            except TypeError as exc:
                raise ValueError("Malformed caller lock") from exc
        if not isinstance(item,ProtectedSpan) or item.source!="caller" or item.reason!="caller_lock":
            raise ValueError("Expected explicit caller lock")
        if (type(item.start) is not int or type(item.end) is not int or
            not 0<=item.start<item.end<=len(text) or text[item.start:item.end]!=item.surface):
            raise ValueError("Caller lock offset/surface mismatch")
        result.append(item)
    result.sort(key=lambda s:(s.start,s.end))
    if any(a.end>b.start for a,b in zip(result,result[1:])):
        raise ValueError("Overlapping caller locks")
    return tuple(result)


# Deliberately narrow written forms. URL recognition is not a full URL
# validator; balanced trailing parentheses and quoted local parts are deferred.
_PATTERNS=(
    ("opaque_electronic","ELECTRONIC",re.compile(r"(?<![\w@])https?://[^\s<>«»“”\"']+",re.I)),
    ("opaque_electronic","ELECTRONIC",re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?=$|[^\w@-])")),
    ("opaque_identifier","IDENTIFIER",re.compile(r"(?<![\w.-])v[0-9]+(?:\.[0-9]+){1,4}(?![\w.-][\w])",re.I)),
    ("opaque_identifier","IDENTIFIER",re.compile(r"(?<![\w.-])[A-Za-z0-9][A-Za-z0-9_-]*\d[A-Za-z0-9_-]*\.(?:csv|jsonl?|txt|pdf|docx|xlsx|zip|wav|mp3)(?![\w.-][\w])",re.I)),
)
_LABELLED=re.compile(r"(?<!\w)(?:артикул|серійний\s+номер|інвентарний\s+номер|ідентифікатор)\s*[:=]?\s+(?P<value>[A-Za-zА-Яа-яІіЇїЄєҐґ0-9]+(?:[-_][A-Za-zА-Яа-яІіЇїЄєҐґ0-9]+)+)(?![\w_-])",re.I)


def detect_structural(text):
    found=[]
    for reason,kind,pattern in _PATTERNS:
        for m in pattern.finditer(text):
            start,end=m.span()
            if reason=="opaque_electronic" and m.group().lower().startswith(("https://","http://")):
                # Ordinary terminal punctuation is outside the opaque span.
                while end>start and text[end-1] in ".,;!?":
                    end-=1
                while end>start and text[end-1]==")" and text[start:end].count(")")>text[start:end].count("("):
                    end-=1
                if end<=start or not re.match(r"https?://[^/\s.]+\.[^/\s]+",text[start:end],re.I):
                    continue
            found.append(ProtectedSpan(start,end,text[start:end],reason,"automatic",kind))
    for m in _LABELLED.finditer(text):
        value=m.group("value")
        if not (any(ch.isalpha() for ch in value) and any("0"<=ch<="9" for ch in value)):
            continue
        start,end=m.span("value")
        found.append(ProtectedSpan(start,end,value,"opaque_identifier","automatic","IDENTIFIER"))
    # Nested automatic detections are redundant, but partial overlaps
    # remain protected rather than choosing a potentially unsafe boundary.
    result=[]
    for s in sorted(set(found),key=lambda s:(s.start,-s.end,s.reason)):
        if not any(p.start<=s.start and s.end<=p.end for p in result):
            result.append(s)
    return tuple(result)


def intersects(start,end,protected):
    return any(start<p.end and p.start<end for p in protected)


class ProtectedSelector:
    """Reject overlapping decisions before semantic/MLM provider invocation."""
    def __init__(self, selector, protected):
        self.selector=selector
        self.protected=tuple(protected)

    def choose(self, context):
        if intersects(context.span.start,context.span.end,self.protected):
            return Decision(context.span,"abstained","protected_source_interval")
        return self.selector.choose(context)


def verify_protected_selection(analysis, selection, protected):
    """Independent edit gate; do not accept a plugin's unverified output."""
    alternatives={a.alternative_id:a for a in analysis.alternatives}
    choices=[]
    for d in selection.decisions:
        if d.choice is None:
            continue
        a=alternatives.get(d.choice.alternative_id)
        if a is None or intersects(d.span.start,d.span.end,protected) or intersects(a.span.start,a.span.end,protected):
            raise ValueError("Protected interval edit violation")
        choices.append(d.choice)
    if reconstruct(analysis,choices)!=selection.text:
        raise ValueError("Selection does not match source reconstruction")
