"""Reference scanner-first implementation retained from v0.4.0."""
import re
from ..results import Result, Trace

def execute(text, scan, rules, locale, units, locale_id):
    parts, trace, cursor = [], [], 0
    for span in scan.finditer(text):
        start, end = span.span()
        raw = span[0]
        replacement, rule_id, status, reason = raw, None, 'unresolved', 'unsupported_shape'
        attributes = None
        # Compact m/K/B etc. may be a scale or unit under an English
        # notation convention. Defer instead of choosing a MEASURE reading.
        compact_ambiguity = locale_id != 'uk-UA' and re.fullmatch(r'[+\-−]?[0-9][0-9,.]*[mKBT]', raw)
        if compact_ambiguity:
            reason = 'ambiguous_scale_or_unit'
        for compiled in (() if compact_ambiguity else rules):
            rule = compiled.spec
            match = compiled.regex.fullmatch(raw)
            if not match:
                continue
            rule_id = rule.id
            try:
                parsed = rule.parse(match, locale, units)
                attributes = parsed.attributes()
                replacement = rule.render(parsed)
                status, reason = 'resolved', None
            except ValueError as exc:
                reason = str(exc)
            break  # Never fall through after a recognized invalid match.
        parts.extend((text[cursor:start], replacement))
        trace.append(Trace(start, end, raw, replacement, rule_id, status, reason, attributes))
        cursor = end
    parts.append(text[cursor:])
    return Result(''.join(parts), tuple(trace))
