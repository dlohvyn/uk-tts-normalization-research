"""Context is observation, not a transformation span or a linguistic analysis."""
from dataclasses import dataclass
import re

_TOKEN = re.compile(r"[^\W_]+(?:[’'ʼ][^\W_]+)*|[^\w\s]|_", re.UNICODE)

@dataclass(frozen=True)
class ContextToken:
    start: int
    end: int
    text: str

@dataclass(frozen=True)
class ContextView:
    source: str
    start: int
    end: int
    locale_id: str
    window: int = 64

    def __post_init__(self):
        if not 0 <= self.start < self.end <= len(self.source):
            raise ValueError('invalid_context_span')
        if type(self.window) is not int or self.window < 0:
            raise ValueError('invalid_context_window')

    @property
    def original(self): return self.source[self.start:self.end]
    @property
    def left(self): return self.source[max(0,self.start-self.window):self.start]
    @property
    def right(self): return self.source[self.end:self.end+self.window]

    def _tokens(self, a, b):
        return tuple(ContextToken(a+m.start(),a+m.end(),m[0])
                     for m in _TOKEN.finditer(self.source[a:b]))

    @property
    def left_tokens(self): return self._tokens(max(0,self.start-self.window),self.start)
    @property
    def right_tokens(self): return self._tokens(self.end,min(len(self.source),self.end+self.window))
