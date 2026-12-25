"""ARCH-03: replaceable contextual selection on fixed primary boundaries.

Only existing candidates may be selected. Rules are development heuristics,
not learned probabilities or independently validated linguistic gold.
"""
from dataclasses import dataclass, asdict, replace
import hashlib
import json
import re
from typing import Protocol

from .hypothesis_analysis import AnalysisResult, Alternative, analyze_sentence
from .contracts import Span, SurfaceComponent, surface_components
from .reconstruction import Choice, reconstruct


@dataclass(frozen=True)
class Evidence:
    rule: str
    matched: str
    target_class: str
    interpretation: str | None = None


@dataclass(frozen=True)
class SelectionContext:
    text: str
    span: Span
    alternatives: tuple[Alternative, ...]
    primary_path_id: int


@dataclass(frozen=True)
class Decision:
    span: Span
    status: str
    reason: str
    choice: Choice | None = None
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True)
class SelectionResult:
    text: str
    decisions: tuple[Decision, ...]


class Selector(Protocol):
    def choose(self, context: SelectionContext) -> Decision:
        ...


# Anchored labels, rather than scanning an entire sentence for keywords.
# Explicit field names are a deliberately small high-precision reference.
RULES = (
    ("duration_hms", r"тривалість\s*\(\s*год:хв:с\s*\)", "DURATION", "HMS"),
    ("duration_hm", r"тривалість\s*\(\s*год:хв\s*\)", "DURATION", "HM"),
    ("duration_ms", r"тривалість\s*\(\s*хв:с\s*\)", "DURATION", "MS"),
    ("digit_code", r"(?:пін[-‑ ]код|pin[-‑ ]код|код)", "DIGIT", None),
    ("cardinal_count", r"кількість", "CARDINAL", None),
    ("clock_label", r"час", "TIME", None),
    ("duration_label", r"тривалість", "DURATION", None),
    ("date_label", r"дата", "DATE", None),
    ("fraction_label", r"дріб", "FRACTION", None),
)
# A colon or equals sign identifies a label; unmarked running prose
# is intentionally deferred until richer context/morphology is available.
PATTERNS = tuple((name, re.compile(r"(?<![\w-])(?:" + pattern +
                  r")\s*[:=]\s*[\(«“]*\s*$", re.IGNORECASE), kind, mode)
                 for name, pattern, kind, mode in RULES)


def context_evidence(context: SelectionContext):
    left = context.text[max(0, context.span.start - 96):context.span.start]
    return tuple(Evidence(name, match.group(0), kind, mode)
                 for name, pattern, kind, mode in PATTERNS
                 if (match := pattern.search(left)) is not None)


def _interpretation(alt):
    kind = alt.span.semiotic_class
    # Locale tags describe the same declared format, not a second
    # semantic class. DIGIT's current automatic reading is by digit.
    if kind == "DIGIT":
        return (kind, "DIGIT_BY_DIGIT")
    if kind == "DURATION":
        return (kind, alt.interpretation)
    return (kind, None)


def _scope_evidence(evidence, surface):
    # Do not apply a generic field label to a complete specialized
    # quantity (e.g. "Кількість: 5 кг").
    if re.fullmatch(r"[0-9]+(?:[ \u00a0\u202f][0-9]+)*", surface):
        kinds = ("CARDINAL", "DIGIT")
    elif re.fullmatch(r"[0-9]+:[0-9]{2}(?::[0-9]{2})?", surface):
        kinds = ("TIME", "DURATION")
    elif re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}(?:/[0-9]{2,4})?", surface):
        kinds = ("DATE", "FRACTION")
    else:
        kinds = ()
    return tuple(e for e in evidence if e.target_class in kinds)


class RuleSelector:
    """A conservative reference; no inference of grammatical features."""

    def choose(self, context):
        span = context.span
        alts = context.alternatives
        evidence = _scope_evidence(context_evidence(context), span.surface)

        def keep(reason, status="abstained"):
            return Decision(span, status, reason, evidence=evidence)

        if not alts:
            return keep("no_supported_hypothesis", "unclassified")
        groups = {}
        for alt in alts:
            groups.setdefault(_interpretation(alt), []).append(alt)
        if evidence:
            targets = {(e.target_class, e.interpretation) for e in evidence}
            if len(targets) != 1:
                return keep("conflicting_context_evidence")
            kind, mode = next(iter(targets))
            matches = [key for key in groups if key[0] == kind and
                       (mode is None or key[1] == mode)]
            if not matches:
                return keep("requested_interpretation_unavailable")
            if len(matches) != 1:
                return keep("context_does_not_resolve_interpretation")
            group = groups[matches[0]]
            reason = "explicit_context_rule"
        else:
            if len(groups) != 1:
                return keep("ambiguous_interpretation")
            if span.semiotic_class is None:
                return keep("unclassified_without_context")
            group = next(iter(groups.values()))
            if group[0].span.semiotic_class != span.semiotic_class:
                return keep("nonprimary_without_context")
            reason = "wf_st_default"
        # Prefer the primary path's relation when it is compatible with
        # the selected interpretation. Never compare costs across relations.
        primary = [a for a in group if context.primary_path_id in a.path_ids]
        eligible = primary or group
        winners = {}
        for alt in eligible:
            if not alt.candidates:
                continue
            # Lexical variants encode different possible readings, not
            # reliable contextual preferences. Abstain on distinct outputs.
            if alt.span.semiotic_class in ("ABBREVIATION", "LETTERS", "SYMBOL"):
                if len({c.text for c in alt.candidates}) > 1 or alt.candidate_limit_reached:
                    return keep("unresolved_lexical_reading")
            lowest = min(c.cost for c in alt.candidates)
            for i, candidate in enumerate(alt.candidates):
                if candidate.cost == lowest:
                    winners.setdefault(candidate.text, Choice(alt.alternative_id, i))
        if len(winners) != 1:
            return keep("ambiguous_or_empty_verbalization")
        # This is a grammar default within a class, not morphology inference.
        return Decision(span, "selected", reason, next(iter(winners.values())), evidence)


def select_analysis(analysis: AnalysisResult, selector: Selector | None = None):
    """Select only exact primary-span alternatives. Reject invalid plugin choices.

    Different-boundary paths remain diagnostic evidence, not automatically
    composable edits. Nonselected text is preserved without claiming success.
    """
    if not isinstance(analysis, AnalysisResult):
        raise TypeError("Expected AnalysisResult")
    selector = RuleSelector() if selector is None else selector
    primary = [p for p in analysis.paths if p.primary]
    if len(primary) != 1:
        raise ValueError("Expected exactly one primary path")
    path = primary[0]
    by_span = {}
    for alt in analysis.alternatives:
        by_span.setdefault((alt.span.start, alt.span.end), []).append(alt)
    decisions, choices = [], []
    for span in path.spans:
        alts = tuple(by_span.get((span.start, span.end), ()))
        context = SelectionContext(analysis.text, span, alts, path.path_id)
        decision = selector.choose(context)
        if not isinstance(decision, Decision) or decision.span != span:
            raise ValueError("Selector returned invalid span decision")
        if decision.status not in ("selected", "abstained", "unclassified"):
            raise ValueError("Unknown decision status")
        if (decision.status == "selected") != (decision.choice is not None):
            raise ValueError("Selection status and choice disagree")
        if decision.choice is not None:
            if not isinstance(decision.choice, Choice) or type(decision.choice.alternative_id) is not int or type(decision.choice.candidate_index) is not int:
                raise ValueError("Invalid selector choice")
            match = next((a for a in alts if a.alternative_id == decision.choice.alternative_id), None)
            if match is None or not 0 <= decision.choice.candidate_index < len(match.candidates):
                raise ValueError("Selector choice outside available span candidates")
            choices.append(decision.choice)
        decisions.append(decision)
    return SelectionResult(reconstruct(analysis, choices), tuple(decisions))


def normalize_contextual(text, *, selector=None, **analysis_options):
    """Return the analysis and selected result; existing backends unchanged."""
    analysis = analyze_sentence(text, **analysis_options)
    return analysis, select_analysis(analysis, selector)


# ARCH-04: provider-neutral, closed-set fallback. Runtime-only module:
# do not add dependencies to grammar construction.
FALLBACK_REASONS = frozenset((
    "ambiguous_interpretation", "context_does_not_resolve_interpretation",
    "unresolved_lexical_reading", "ambiguous_or_empty_verbalization",
))
PACKET_VERSION = "1.0"


@dataclass(frozen=True)
class CandidateOption:
    candidate_id: str
    choice: Choice
    semiotic_class: str
    interpretation: str | None
    text: str
    verbalization_cost: float
    source: str
    path_ids: tuple[int, ...]
    field: str
    candidate_limit_reached: bool


@dataclass(frozen=True)
class FallbackRequest:
    schema_version: str
    request_id: str
    span: Span
    profile: str
    format_locale: str | None
    left_context: str
    right_context: str
    components: tuple[SurfaceComponent, ...]
    reason: str
    evidence: tuple[Evidence, ...]
    options: tuple[CandidateOption, ...]
    path_limit_reached: bool
    probe_limit_reached: bool


@dataclass(frozen=True)
class FallbackResponse:
    request_id: str
    candidate_id: str | None  # None is explicit abstention


class BatchResolver(Protocol):
    def resolve_batch(self, requests: tuple[FallbackRequest, ...]) -> tuple[FallbackResponse, ...]:
        ...


@dataclass(frozen=True)
class FallbackPlan:
    requests: tuple[FallbackRequest, ...]
    eligible_count: int
    deferred_count: int


@dataclass(frozen=True)
class FallbackOutcome:
    selection: SelectionResult
    plan: FallbackPlan
    status: str
    resolved_count: int
    error: str | None = None


def _options(analysis, decision):
    alts = [a for a in analysis.alternatives
            if (a.span.start, a.span.end, a.span.surface) ==
            (decision.span.start, decision.span.end, decision.span.surface)]
    options = []
    for alt in alts:
        kind, mode = _interpretation(alt)
        # Do not override explicit rule constraints, including a requested
        # DURATION family with unresolved positional mode.
        if decision.evidence and not all(
                e.target_class == kind and (e.interpretation is None or e.interpretation == mode)
                for e in decision.evidence):
            continue
        for index, candidate in enumerate(alt.candidates):
            options.append(CandidateOption(
                f"c{len(options)}", Choice(alt.alternative_id, index), kind,
                mode, candidate.text, candidate.cost, alt.source, alt.path_ids,
                alt.span.field, alt.candidate_limit_reached))
    return tuple(options)


def _request_id(request):
    payload = json.dumps(asdict(replace(request, request_id="")), ensure_ascii=False,
                         sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def plan_fallback(analysis: AnalysisResult, selection: SelectionResult, *,
                  max_requests=32, context_chars=96, max_options=64):
    """Only typed, ambiguous, closed-set decisions are eligible.

    Never send unclassified spans or unavailable/invalid interpretations.
    Do not silently truncate options: defer a whole request when over budget.
    Request IDs bind the exact packet, not a permanent dataset identifier.
    """
    for value, upper, name in ((max_requests, 64, "max_requests"),
                               (context_chars, 256, "context_chars"),
                               (max_options, 256, "max_options")):
        if type(value) is not int or not 1 <= value <= upper:
            raise ValueError(f"{name} must be in 1..{upper}")
    primary = [p for p in analysis.paths if p.primary]
    if len(primary) != 1 or tuple(d.span for d in selection.decisions) != primary[0].spans:
        raise ValueError("Selection does not match primary analysis")
    requests, eligible, deferred = [], 0, 0
    for decision in selection.decisions:
        span = decision.span
        if (decision.status != "abstained" or span.semiotic_class is None or
                decision.reason not in FALLBACK_REASONS):
            continue
        if analysis.text[span.start:span.end] != span.surface:
            raise ValueError("Source/span mismatch")
        options = _options(analysis, decision)
        distinct = {(o.semiotic_class, o.interpretation, o.text) for o in options}
        if len(distinct) < 2:
            continue
        eligible += 1
        if len(options) > max_options or len(requests) >= max_requests:
            deferred += 1
            continue
        request = FallbackRequest(
            PACKET_VERSION, "", span, analysis.profile, analysis.format_locale,
            analysis.text[max(0, span.start-context_chars):span.start],
            analysis.text[span.end:span.end+context_chars],
            surface_components(span), decision.reason, decision.evidence, options,
            analysis.path_limit_reached, analysis.probe_limit_reached)
        requests.append(replace(request, request_id=_request_id(request)))
    return FallbackPlan(tuple(requests), eligible, deferred)


def apply_fallback(analysis: AnalysisResult, selection: SelectionResult, plan: FallbackPlan,
                   responses):
    """Validate the entire response batch before applying any choice.

    Only IDs are accepted, never generated verbalizations. A missing,
    duplicate, unknown or mismatched response invalidates the whole batch.
    """
    primary = [p for p in analysis.paths if p.primary]
    if len(primary) != 1 or tuple(d.span for d in selection.decisions) != primary[0].spans:
        raise ValueError("Selection does not match primary analysis")
    by_request = {r.request_id: r for r in plan.requests}
    if len(by_request) != len(plan.requests):
        raise ValueError("Duplicate fallback request ID")
    by_span = {(d.span.start, d.span.end): d for d in selection.decisions}
    updates = {}
    seen = set()
    seen_spans = set()
    for response in responses:
        if not isinstance(response, FallbackResponse) or type(response.request_id) is not str:
            raise ValueError("Invalid response type")
        if response.request_id not in by_request or response.request_id in seen:
            raise ValueError("Unknown or duplicate response ID")
        seen.add(response.request_id)
        request = by_request[response.request_id]
        key = (request.span.start, request.span.end)
        original = by_span.get(key)
        if key in seen_spans:
            raise ValueError("Duplicate span in fallback batch")
        seen_spans.add(key)
        if original is None or original.span != request.span or original.status != "abstained":
            raise ValueError("Request does not match an abstained span")
        # Verify packet content against current analysis, not only the
        # provider's IDs. A stale or edited packet cannot authorize edits.
        if (request.schema_version != PACKET_VERSION or
                request.profile != analysis.profile or request.format_locale != analysis.format_locale or
                request.reason != original.reason or request.evidence != original.evidence or
                original.span.semiotic_class is None or original.reason not in FALLBACK_REASONS or
                request.options != _options(analysis, original) or
                len({(o.semiotic_class, o.interpretation, o.text) for o in request.options}) < 2 or
                request.components != surface_components(original.span) or
                request.path_limit_reached != analysis.path_limit_reached or
                request.probe_limit_reached != analysis.probe_limit_reached or
                not analysis.text[:original.span.start].endswith(request.left_context) or
                not analysis.text[original.span.end:].startswith(request.right_context) or
                max(len(request.left_context), len(request.right_context)) > 256 or
                request.request_id != _request_id(request)):
            raise ValueError("Stale or modified fallback request")
        if response.candidate_id is None:
            continue
        if type(response.candidate_id) is not str:
            raise ValueError("Invalid candidate ID")
        option = next((o for o in request.options if o.candidate_id == response.candidate_id), None)
        if option is None or key in updates:
            raise ValueError("Unknown candidate or duplicate span")
        updates[key] = replace(original, status="selected", reason="closed_set_fallback",
                               choice=option.choice)
    if seen != set(by_request):
        raise ValueError("Incomplete response batch")
    decisions = tuple(updates.get((d.span.start, d.span.end), d) for d in selection.decisions)
    choices = [d.choice for d in decisions if d.choice is not None]
    return SelectionResult(reconstruct(analysis, choices), decisions)


def resolve_fallback(analysis: AnalysisResult, selection: SelectionResult,
                     resolver: BatchResolver | None = None, **limits):
    """No provider by default; fail closed on provider or validation failure."""
    plan = plan_fallback(analysis, selection, **limits)
    if not plan.requests:
        return FallbackOutcome(selection, plan, "no_requests", 0)
    if resolver is None:
        return FallbackOutcome(selection, plan, "planned", 0)
    try:
        responses = resolver.resolve_batch(plan.requests)
        result = apply_fallback(analysis, selection, plan, responses)
    except Exception as exc:
        # Do not expose provider payloads or credentials in diagnostics.
        return FallbackOutcome(selection, plan, "provider_or_validation_error", 0,
                               type(exc).__name__)
    return FallbackOutcome(result, plan, "completed",
                           sum(before.status == "abstained" and after.reason == "closed_set_fallback"
                               for before, after in zip(selection.decisions, result.decisions)))
