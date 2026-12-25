"""Common eligibility filters and selection diagnostics."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from .candidates import Candidate
from .passes import _word_boundary, _COMPACT
from .selection_strategies import SelectionConfig, SelectionStrategy, choose


@dataclass(frozen=True)
class Decision:
    index: int
    start: int
    end: int
    original: str
    rule_id: str
    semiotic_class: str
    priority: int
    disposition: str
    reason: str | None = None
    conflicts_with: int | None = None


def select(text, candidates, locale_id, scan=None, config=None, *, guards=None, locale=None, units=None, validation=None, hard_reasons=None, classifications=()):
    """Eligibility is independent of ranking. Realization still follows selection."""
    config = SelectionConfig() if config is None else config
    envelopes = tuple(m.span() for m in scan.finditer(text)) if scan is not None else ()
    required = {}
    if guards is not None or classifications:
        from ..context.guards import merge_regions
        from ..context.disambiguation import classification_constraints
        extra, classification_hard, required = classification_constraints(classifications,candidates)
        regions = guards.regions(text, locale_id) if guards is not None else ()
        envelopes, hard = merge_regions(envelopes + extra, regions + classification_hard)
        hard_reasons.update(hard)
    else:
        hard = {}
    ends = tuple(b for _, b in envelopes)
    ambiguous = {(a,b) for a,b in envelopes if locale_id != 'uk-UA' and _COMPACT.fullmatch(text[a:b])}
    eligible, reasons = [], {}
    for c in candidates:
        a,b = c.start,c.end
        reason = None
        if not _word_boundary(text,a,b):
            reason = 'word_boundary'
        else:
            k = bisect_right(ends,a)
            if k < len(envelopes) and envelopes[k][0] < b:
                if envelopes[k] in hard:
                    reason = hard[envelopes[k]]
                elif envelopes[k] != (a,b):
                    reason = 'protected_envelope'
                elif (a,b) in ambiguous:
                    reason = 'ambiguous_scale_or_unit'
        if reason is None and (a,b) in required and c.rule.spec.semiotic_class != required[(a,b)]:
            reason = 'classification:class_mismatch:' + required[(a,b)]
        if reason is None and guards is not None:
            reason = guards.reject(text, c, locale_id)
        if reason is None:
            eligible.append(c)
        else:
            reasons[c.index] = reason
    if guards is not None and guards.prevalidate:
        # Parse every eligible match once. A validated same-span, same-class alternative
        # may replace a failed interpretation, never a mere subspan.
        valid_spans = set()
        for c in eligible:
            try:
                parsed = c.rule.spec.parse(c.match, locale, units)
                validation[c.index] = (parsed, None)
                valid_spans.add((c.start,c.end,c.rule.spec.semiotic_class))
            except ValueError as exc:
                validation[c.index] = (None, str(exc) or 'semantic_parse_failed')
        filtered=[]
        for c in eligible:
            error=validation[c.index][1]
            if error is not None and (c.start,c.end,c.rule.spec.semiotic_class) in valid_spans:
                reasons[c.index]='semantic_invalid:' + error
            else:
                # No equal-span, same-class valid alternative: retain the existing
                # conservative unresolved-claim behavior for this candidate.
                filtered.append(c)
        eligible=filtered
    accepted = choose(eligible, config)
    selected = {c.index for c in accepted}
    # Legacy greedy diagnostics choose the blocker that was already present at
    # rejection time, preferring the closest preceding interval. Reconstruct
    # this ordering without rerunning the selection algorithm.
    from .selection_strategies import priority_key
    starts = [c.start for c in accepted]
    decisions = []
    for c in candidates:
        a,b = c.start,c.end
        reason, blocker = reasons.get(c.index), None
        if reason is None and c.index not in selected:
            k = bisect_left(starts,a)
            conflicts = []
            if k and accepted[k-1].end > a:
                conflicts.append(accepted[k-1])
            while k < len(accepted) and accepted[k].start < b:
                conflicts.append(accepted[k]); k += 1
                if config.strategy is not SelectionStrategy.GREEDY_PRIORITY:
                    break
            if config.strategy is SelectionStrategy.GREEDY_PRIORITY:
                conflicts = [x for x in conflicts if priority_key(x) < priority_key(c)]
            if conflicts:
                reason, blocker = 'overlap', conflicts[0].index
            else:
                reason = 'not_selected_by_objective'
        spec = c.rule.spec
        decisions.append(Decision(c.index,a,b,text[a:b],spec.id,spec.semiotic_class,spec.priority,
                                  'selected' if reason is None else 'rejected',reason,blocker))
    return accepted, tuple(decisions), envelopes, ambiguous
