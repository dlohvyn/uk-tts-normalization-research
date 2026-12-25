"""Exact local literal cues, including arbitrarily long allowed spacing.
No context truncation: check original lookbehind at computed literal positions.
"""
import re
from functools import lru_cache
from ..patterns import SPACE

_SPACES = ' \u00a0\u202f'

@lru_cache(maxsize=512)
def _compiled(phrase, boundary, required_space, separator):
    tail = SPACE + ('+' if required_space else '*')
    if separator:
        tail += '(?:[:—–-]' + SPACE + '*)?'
    return re.compile(boundary + re.escape(phrase) + tail + r'\Z', re.I)


def literal_suffix(left, phrases, *, boundary=r'(?<![\w-])', required_space=False, separator=True):
    end = len(left.rstrip(_SPACES))
    ends = [end]
    if separator and end and left[end-1] in ':—–-':
        ends.append(len(left[:end-1].rstrip(_SPACES)))
    for phrase in phrases:
        pat = _compiled(phrase, boundary, required_space, separator)
        for e in ends:
            pos = e - len(phrase)
            if pos >= 0 and pat.match(left, pos):
                return True
    return False
