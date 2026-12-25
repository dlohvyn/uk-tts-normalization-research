"""Preserve the sentence role of a consumed abbreviation marker.

A terminal marker remains inside its original canonical span; only its
replacement changes. A literal SYMBOL dot is not an abbreviation marker.
No sentence segmentation is inferred beyond the stated conservative heuristic.
"""
import re

POLICIES = ('preserve_terminal', 'legacy')
_CLOSERS = r'[»”\"\)\]]*'


def terminal_dot(right: str) -> bool:
    """At fragment end, optionally followed by closing delimiters/whitespace."""
    return re.fullmatch(r'[\s»”\"\)\]]*', right) is not None


def line_boundary(right: str) -> bool:
    tail = re.sub(r'^' + _CLOSERS, '', right)
    return bool(re.match(r'[^\S\r\n]*[\r\n]', tail)
                and tail.lstrip() and tail.lstrip()[0].isalnum())


def sentence_boundary(right: str) -> bool:
    if terminal_dot(right):
        return True
    # A following capitalized token or a line break is an engineering hint,
    # not a complete sentence boundary detector. Do not add a dot before a
    # comma, semicolon or other explicit punctuation.
    tail = re.sub(r'^' + _CLOSERS, '', right)
    if line_boundary(right):
        return True
    m = re.match(r'\s+([^\s])', tail)
    return bool(m and m[1].isupper())


def preserve_consumed_dot(source, end, raw, replacement, rule_id):
    if (raw.endswith('.') and not replacement.endswith('.')
            and rule_id.split('.')[0] in {'CARDINAL','DECIMAL','FRACTION','DATE','TIME','DURATION','MEASURE','MONEY'}
            and sentence_boundary(source[end:])):
        return replacement + '.'
    return replacement
