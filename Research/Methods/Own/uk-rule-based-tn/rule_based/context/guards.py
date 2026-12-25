"""Conservative, opt-in guards. No class inference or morphology here."""
from dataclasses import dataclass
from collections.abc import Callable
import re
from .view import ContextView

@dataclass(frozen=True)
class ProtectedRegion:
    start: int
    end: int
    reason: str

# A narrow robustness probe: unknown slash-connected alphabetic tail.
# Not a claim that these expressions are malformed FRACTIONs in every domain.
_SLASH_TAIL = re.compile(r'(?<!\w)[+\-−]?[0-9]+[/⁄∕]+[^\W\d_][\w]*(?:[/⁄∕]+[\w]+)*')

def slash_tail_regions(text, locale_id):
    return tuple(ProtectedRegion(m.start(),m.end(),'unsupported_slash_tail')
                 for m in _SLASH_TAIL.finditer(text))

@dataclass(frozen=True)
class GuardConfig:
    window: int = 64
    region_finders: tuple[Callable, ...] = (slash_tail_regions,)
    candidate_guards: tuple[Callable, ...] = ()
    prevalidate: bool = True

    def __post_init__(self):
        if type(self.window) is not int or self.window < 0:
            raise ValueError('invalid_context_window')
        if type(self.prevalidate) is not bool:
            raise TypeError('prevalidate must be bool')
        for name in ('region_finders','candidate_guards'):
            value = tuple(getattr(self,name))
            if not all(callable(f) for f in value): raise TypeError(name)
            object.__setattr__(self,name,value)

    def regions(self, text, locale_id):
        regions=[]
        for finder in self.region_finders:
            for r in finder(text,locale_id):
                if (not isinstance(r,ProtectedRegion) or not 0<=r.start<r.end<=len(text)
                    or not isinstance(r.reason,str) or not r.reason):
                    raise ValueError('invalid_protected_region')
                regions.append(r)
        return tuple(regions)

    def reject(self, text, candidate, locale_id):
        view=ContextView(text,candidate.start,candidate.end,locale_id,self.window)
        for guard in self.candidate_guards:
            reason=guard(view,candidate.rule.spec)
            if reason is not None:
                if not isinstance(reason,str) or not reason: raise ValueError('invalid_guard_reason')
                return reason
        return None


def merge_regions(envelopes, hard):
    """Union intersecting regions, but not merely adjacent regions."""
    entries = sorted([(a,b,()) for a,b in envelopes]+[(r.start,r.end,(r.reason,)) for r in hard])
    merged=[]
    for a,b,reasons in entries:
        if merged and a<merged[-1][1]:
            x,y,old=merged[-1]
            merged[-1]=(x,max(y,b),tuple(sorted(set(old+reasons))))
        else: merged.append((a,b,reasons))
    return tuple((a,b) for a,b,_ in merged), {(a,b):'|'.join(rs) for a,b,rs in merged if rs}
