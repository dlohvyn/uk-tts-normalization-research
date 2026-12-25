"""Ordered, single-pass-per-rule replacement with original-coordinate provenance.

Sequential and priority variants differ ONLY in the order supplied by the
caller. Rules discover matches directly; the optional legacy numeric scanner
acts as an envelope veto, never as a prerequisite for discovery.
"""
from bisect import bisect_right
import re
from ..registry import RuleConfigurationError
from ..results import Result, Trace

_WORD = re.compile(r'\w')
_COMPACT = re.compile(r'[+\-−]?[0-9][0-9,.]*[mKBT]')


def _word_boundary(text, start, end):
    return ((start == 0 or not _WORD.fullmatch(text[start - 1]))
            and (end == len(text) or not _WORD.fullmatch(text[end])))


def _source_span(provenance, start, end):
    """Reject generated, previously claimed and discontinuous source ranges."""
    first = provenance[start]
    if first is None:
        return None
    if any(pos != first + i for i, pos in enumerate(provenance[start:end])):
        return None
    return first, first + end - start


def execute(text, rules, locale, units, locale_id, scan=None):
    current = text
    provenance = list(range(len(text)))
    trace = []
    claimed = set()
    envelopes = tuple(m.span() for m in scan.finditer(text)) if scan is not None else ()
    ends = tuple(end for _, end in envelopes)
    ambiguous = {(a, b) for a, b in envelopes if locale_id != 'uk-UA'
                 and _COMPACT.fullmatch(text[a:b])}

    for compiled in rules:
        spec = compiled.spec
        changes = []
        # Regex matching takes place on the live text at the start of this pass.
        # One finditer per rule; no fixed-point iteration or generated-text rewrite.
        for match in compiled.regex.finditer(current):
            i, j = match.span()
            if i == j:
                raise RuleConfigurationError(f'{spec.id}: zero-width runtime match')
            original_span = _source_span(provenance, i, j)
            if original_span is None:
                continue
            a, b = original_span
            if not _word_boundary(text, a, b):
                continue
            k = bisect_right(ends, a)
            if k < len(envelopes) and envelopes[k][0] < b:
                if envelopes[k] != (a, b) or (a, b) in ambiguous:
                    continue
            raw = text[a:b]
            replacement, attributes, reason, status = raw, None, None, 'resolved'
            try:
                parsed = spec.parse(match, locale, units)
                attributes = parsed.attributes()
                replacement = spec.render(parsed)
                if not isinstance(replacement, str):
                    raise TypeError(f'{spec.id}: renderer must return str')
            except ValueError as exc:
                reason, status = str(exc), 'unresolved'
            trace.append(Trace(a, b, raw, replacement, spec.id, status, reason, attributes))
            claimed.add((a, b))
            changes.append((i, j, replacement))
        # Reconstruct live text and aligned provenance once per pass. Even an
        # unchanged or rejected match is locked, preventing fallback to subparts.
        if changes:
            parts, aligned, cursor = [], [], 0
            for i, j, replacement in changes:
                parts.extend((current[cursor:i], replacement))
                aligned.extend(provenance[cursor:i])
                aligned.extend([None] * len(replacement))
                cursor = j
            parts.append(current[cursor:])
            aligned.extend(provenance[cursor:])
            current, provenance = ''.join(parts), aligned

    # Protected but unclaimed envelopes are visible as unresolved, not PLAIN.
    for a, b in envelopes:
        if (a, b) not in claimed:
            raw = text[a:b]
            reason = 'ambiguous_scale_or_unit' if (a, b) in ambiguous else 'unsupported_shape'
            trace.append(Trace(a, b, raw, raw, None, 'unresolved', reason))
    trace.sort(key=lambda item: item.start)
    return Result(current, tuple(trace))
