"""Original-text discovery, independent selection and single reconstruction."""
from dataclasses import dataclass
from ..results import Result, Trace
from .candidates import generate
from .selection import Decision, select


@dataclass(frozen=True)
class CandidateReport:
    result: Result
    decisions: tuple[Decision, ...]


@dataclass(frozen=True)
class DisambiguationReport(CandidateReport):
    classifications: tuple


@dataclass(frozen=True)
class GrammarReport(DisambiguationReport):
    grammar_resolutions: tuple


def inspect(text, rules, locale, units, locale_id, scan=None, config=None, guards=None, disambiguation=None, recognition_scan=None, grammar=None, punctuation_policy="legacy"):
    candidates = generate(text, rules)
    classifications = disambiguation.inspect(text,locale_id,recognition_scan) if disambiguation is not None else ()
    validation, hard_reasons = {}, {}
    chosen, decisions, envelopes, ambiguous = select(text,candidates,locale_id,scan,config,
        guards=guards,locale=locale,units=units,validation=validation,hard_reasons=hard_reasons,classifications=classifications)
    trace = []
    resolutions = []
    claimed = set()
    for c in chosen:
        a,b = c.start,c.end
        raw = text[a:b]
        spec = c.rule.spec
        attributes,reason,status,replacement = None,None,'resolved',raw
        try:
            if c.index in validation:
                parsed,error=validation[c.index]
                if error is not None: raise ValueError(error)
            else:
                parsed = spec.parse(c.match,locale,units)
            attributes = parsed.attributes()
            if grammar is not None and spec.contextual_render is not None:
                from ..context.view import ContextView
                resolved = grammar.resolve(ContextView(text,a,b,locale_id,grammar.window),spec,parsed)
                resolutions.append(resolved)
                if resolved.replacement is None:
                    raise ValueError("grammar:" + resolved.reason)
                rendered = resolved.replacement
            else:
                rendered = spec.render(parsed)
            if not isinstance(rendered,str):
                raise TypeError(f'{spec.id}: renderer must return str')
            if punctuation_policy == "preserve_terminal":
                from ..punctuation import preserve_consumed_dot
                rendered = preserve_consumed_dot(text,b,raw,rendered,spec.id)
            replacement = rendered
        except ValueError as exc:
            status,reason = 'unresolved',str(exc)
        trace.append(Trace(a,b,raw,replacement,spec.id,status,reason,attributes))
        claimed.add((a,b))
    vetoes = {}
    if guards is not None:
        for d in decisions:
            if d.reason:
                vetoes.setdefault((d.start,d.end),set()).add(d.reason)
    for a,b in envelopes:
        if (a,b) not in claimed:
            raw = text[a:b]
            reason = hard_reasons.get((a,b), 'ambiguous_scale_or_unit' if (a,b) in ambiguous else 'unsupported_shape')
            # Keep contextual veto evidence for an exact protected span.
            # Do not turn every rejected subspan into an extra top-level trace.
            if guards is not None and reason == 'unsupported_shape':
                exact = vetoes.get((a,b),set())
                if len(exact)==1 and exact.isdisjoint({'word_boundary','protected_envelope','overlap','not_selected_by_objective'}):
                    reason = next(iter(exact))
            trace.append(Trace(a,b,raw,raw,None,'unresolved',reason))
    trace.sort(key=lambda t:t.start)
    cursor,parts = 0,[]
    for t in trace:
        parts.extend((text[cursor:t.start],t.replacement))
        cursor = t.end
    parts.append(text[cursor:])
    result = Result(''.join(parts),tuple(trace))
    if grammar is not None:
        return GrammarReport(result,decisions,classifications,tuple(resolutions))
    if disambiguation is not None:
        return DisambiguationReport(result,decisions,classifications)
    return CandidateReport(result,decisions)
