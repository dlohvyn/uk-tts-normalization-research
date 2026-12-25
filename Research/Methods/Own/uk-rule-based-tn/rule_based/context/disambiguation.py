"""Opt-in, narrow contextual classification. Evidence scores are heuristic, not probabilities."""
from dataclasses import dataclass, field
from collections import defaultdict
from pathlib import Path
import json
import re
from .view import ContextView
from .guards import ProtectedRegion
from ..locales import LOCALES
from ..patterns import number, alternatives

_RESOURCE = Path(__file__).resolve().parents[1] / 'resources' / 'context_cues.json'
_SPACE = r'[ \u00a0\u202f]'
_DIGITS = re.compile(rf'[0-9]+(?:{_SPACE}+[0-9]+)*')
_SIGNED = re.compile(r'[+−-][0-9]+')
_PAIR = re.compile(r'([0-9]+)([./⁄∕])([0-9]+)')
_CLOCK = re.compile(r'[0-9]+:[0-9]{2}(?::[0-9]{2})?')
_FULL_DATE = re.compile(r'(?:[0-9]{1,2}([./])[0-9]{1,2}\1[0-9]{2,4}|[0-9]{4}-[0-9]{2}-[0-9]{2})')
_AMPM = re.compile(r'[ \u00a0\u202f]+(?:[ap]\.m\.|[ap]m)(?!\w)', re.I)
_LEFT_END = rf'{_SPACE}*(?:[:—–-]{_SPACE}*)?\Z'

@dataclass(frozen=True)
class Cue:
    id: str
    target: str
    side: str
    phrases: tuple[str, ...]

    def __post_init__(self):
        valid={'CARDINAL','DIGIT','IDENTIFIER','TELEPHONE','DATE','DECIMAL','FRACTION','TIME','DURATION','NUMERIC'}
        if (not isinstance(self.id,str) or not self.id or self.target not in valid or self.side not in ('left','right')
            or isinstance(self.phrases,str) or not self.phrases or any(not isinstance(p,str) or not p.strip() for p in self.phrases)):
            raise ValueError('invalid_context_cue')
        object.__setattr__(self,'phrases',tuple(self.phrases))

@dataclass(frozen=True)
class Evidence:
    id: str
    semiotic_class: str
    weight: int
    kind: str

@dataclass(frozen=True)
class Classification:
    start: int
    end: int
    original: str
    possible_classes: tuple[str, ...]
    evidence: tuple[Evidence, ...]
    scores: tuple[tuple[str, int], ...]
    selected_class: str | None
    reason: str


def load_cues(path=_RESOURCE):
    rows=json.loads(Path(path).read_text(encoding='utf-8'))
    cues=[]; ids=set()
    valid={'CARDINAL','DIGIT','IDENTIFIER','TELEPHONE','DATE','DECIMAL','FRACTION','TIME','DURATION','NUMERIC'}
    for r in rows:
        if (not isinstance(r['id'],str) or not r['id'] or r['id'] in ids or r['class'] not in valid
                or r['side'] not in ('left','right') or not isinstance(r['phrases'],list)
                or not r['phrases'] or any(not isinstance(p,str) or not p.strip() for p in r['phrases'])):
            raise ValueError('invalid_context_cue')
        ids.add(r['id']); cues.append(Cue(r['id'],r['class'],r['side'],tuple(r['phrases'])))
    return tuple(cues)

@dataclass(frozen=True)
class DisambiguationConfig:
    window: int = 64
    cues: tuple[Cue,...] = field(default_factory=load_cues)
    minimum_score: int = 3
    minimum_margin: int = 2

    def __post_init__(self):
        for name in ('window','minimum_score','minimum_margin'):
            if type(getattr(self,name)) is not int or getattr(self,name)<(0 if name=='window' else 1):
                raise ValueError('invalid_'+name)
        object.__setattr__(self,'cues',tuple(self.cues))
        if any(not isinstance(c,Cue) for c in self.cues) or len({c.id for c in self.cues})!=len(self.cues):
            raise ValueError('invalid_cues')

    def classify(self, view):
        raw=view.original; locale=LOCALES[view.locale_id]
        # Do not silently reinterpret a separator using a different locale.
        numeric = bool(re.fullmatch(number(locale),raw))
        numeric_class = ('DECIMAL' if locale.decimal in raw else 'CARDINAL') if numeric else None
        possible=set(); evidence=[]
        def add(id, cls, weight, kind):
            evidence.append(Evidence(id,cls,weight,kind))
        pair=_PAIR.fullmatch(raw)
        clock_suffix=_AMPM.search(raw)
        if clock_suffix and re.fullmatch(r'[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?',raw[:clock_suffix.start()]):
            possible={'TIME'}; add('day_period','TIME',3,'structural')
        elif _DIGITS.fullmatch(raw):
            possible={'CARDINAL','DIGIT','IDENTIFIER','TELEPHONE'}
            if numeric_class: add('locale_numeric_shape',numeric_class,1,'structural')
        elif _SIGNED.fullmatch(raw):
            possible={'CARDINAL','TELEPHONE'} if raw.startswith('+') else {'CARDINAL'}
            add('explicit_sign','CARDINAL',1 if raw.startswith('+') else 3,'structural')
        elif re.fullmatch(r'\+[0-9]+(?:[ \u00a0\u202f]+[0-9]+)+',raw):
            possible={'CARDINAL','TELEPHONE'}
            if numeric_class: add('locale_numeric_shape',numeric_class,1,'structural')
        elif _CLOCK.fullmatch(raw):
            possible={'TIME','DURATION'}
        elif _FULL_DATE.fullmatch(raw):
            possible={'DATE'}  # shape only; require context to avoid version/identifier guesses
        elif pair and pair[2] in '/⁄∕':
            possible={'FRACTION','DATE'} if pair[2]=='/' else {'FRACTION'}
            if pair[2]!='/' : add('fraction_slash','FRACTION',3,'structural')
        elif pair and pair[2]=='.' and len(pair[1])<=2 and len(pair[3]) in (1,2,4):
            possible={'DATE'}
            if numeric_class: possible.add(numeric_class); add('locale_decimal_shape',numeric_class,1,'structural')
            # Even with a known locale, a date-like shape is not conclusive.
        elif numeric_class:
            possible={numeric_class}; add('locale_numeric_shape',numeric_class,3,'structural')
        else:
            return None  # Not covered by this classifier; existing behavior applies.
        for cue in self.cues:
            target=numeric_class if cue.target=='NUMERIC' else cue.target
            if target not in possible: continue
            pattern=alternatives(cue.phrases)
            # Use an adjacent anchored cue, not arbitrary keyword proximity.
            if cue.side=='left': matched=re.search(r'(?<!\w)'+pattern+_LEFT_END,view.left,re.I)
            else: matched=re.match(_SPACE+'+'+pattern+r'(?!\w)',view.right,re.I)
            if matched: add(cue.id,target,3,'lexical')
        # Conflicting lexical class evidence is a veto, not a tie-break with format scores.
        lex={e.semiotic_class for e in evidence if e.kind=='lexical'}
        scores=defaultdict(int)
        for e in evidence: scores[e.semiotic_class]+=e.weight
        ranked=sorted(((c,scores[c]) for c in possible),key=lambda x:(-x[1],x[0]))
        top=ranked[0]; runner=ranked[1][1] if len(ranked)>1 else 0
        if len(lex)>1: selected=None; reason='conflicting_lexical_evidence'
        elif top[1]<self.minimum_score: selected=None; reason='insufficient_evidence'
        elif top[1]-runner<self.minimum_margin: selected=None; reason='insufficient_margin'
        else: selected=top[0]; reason='selected_by_evidence'
        return Classification(view.start,view.end,raw,tuple(sorted(possible)),tuple(evidence),tuple(ranked),selected,reason)

    def inspect(self, text, locale_id, scanner):
        result=[]; end=0
        for m in scanner.finditer(text):
            if m.start()<end: continue
            end=m.end()
            # Day period is part of the TIME span; preserve exact punctuation.
            clock=re.match(r'[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?',text[m.start():])
            if clock:
                suffix=_AMPM.match(text,m.start()+clock.end())
                if suffix and suffix.end()>=end: end=suffix.end()
            if re.match(r'[/⁄∕]+[^\W\d_]',text[end:]):
                continue  # incomplete scanner match; existing slash-tail guard owns it
            c=self.classify(ContextView(text,m.start(),end,locale_id,self.window))
            if c: result.append(c)
        return tuple(result)


def classification_constraints(classifications,candidates):
    """Return envelopes, hard preservation regions, and exact-span class restrictions."""
    envelopes=[]; hard=[]; required={}
    available={(c.start,c.end,c.rule.spec.semiotic_class) for c in candidates}
    for c in classifications:
        span=(c.start,c.end); envelopes.append(span)
        if c.selected_class is None:
            hard.append(ProtectedRegion(*span,'classification:'+c.reason))
        elif (*span,c.selected_class) not in available:
            hard.append(ProtectedRegion(*span,'classification:unsupported_class_or_span:'+c.selected_class))
        else:
            required[span]=c.selected_class
    return tuple(envelopes),tuple(hard),required
