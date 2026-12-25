"""Opt-in LM-15 selector; existing grammar/runtime API unchanged.

Experimental supported shapes: bare positive integers, two-field colon
expressions, and short slash expressions with explicit en-US locale.
Select only candidates produced by actual raw-text analysis.
"""
from dataclasses import replace
import math
import re

from .semantic import choose as choose_label, SHAPE_LABELS
from .evidence import evidence_decision
from .integer_evidence import lexical_integer_evidence, syntactic_integer_evidence
from .morphology import permits, predict_features, MORPHOLOGY_STRATEGIES
from nemo_text_processing.text_normalization.uk.contextual_selection import RuleSelector, _interpretation
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def shape_for(surface, locale):
    if re.fullmatch(r"[1-9][0-9]{0,11}",surface):
        return "integer"
    if re.fullmatch(r"[0-9]+:[0-9]{2}",surface):
        return "colon"
    if locale=="en-US" and re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}",surface):
        return "slash"
    return None


def semantic_label(alt):
    kind, mode = _interpretation(alt)
    if kind=="DURATION":
        return f"{kind}/{mode}" if mode else None
    return kind


def candidate_groups(context, shape, evidence):
    """Keep exact surface and explicit anchored-rule constraints."""
    groups={}
    for alt in context.alternatives:
        if (alt.span.start,alt.span.end,alt.span.surface)!=(context.span.start,context.span.end,context.span.surface):
            continue
        kind,mode=_interpretation(alt)
        if evidence and not all(e.target_class==kind and
                                (e.interpretation is None or e.interpretation==mode) for e in evidence):
            continue
        label=semantic_label(alt)
        # Unspecified duration mode is not a concrete HM/MS hypothesis.
        if label is None and kind=="DURATION":
            continue
        if label not in SHAPE_LABELS[shape] or label=="KEEP":
            return None
        group=groups.setdefault(label,{"choices":{},"limited":False})
        group["limited"] |= alt.candidate_limit_reached
        for i,c in enumerate(alt.candidates):
            group["choices"].setdefault(c.text,Choice(alt.alternative_id,i))
    return {label:g for label,g in groups.items() if g["choices"]}


def filter_choices(choices, provenance, features):
    """Never invent a form or infer unknown provenance."""
    if provenance is None or set(choices)!=set(provenance):
        return choices,"provenance_unavailable"
    retained={t:c for t,c in choices.items()
              if any(permits(b,features,"predicted_features") for b in provenance[t])}
    return retained,"predicted_features"


MORPHOLOGY_POLICIES=("none","hard","soft")


def validate_policy(policy, penalty, max_candidates, max_scored_spans):
    if policy not in MORPHOLOGY_POLICIES:
        raise ValueError("Unknown morphology policy")
    if not math.isfinite(penalty) or penalty<0 or (policy=="soft")!=(penalty>0):
        raise ValueError("A positive morphology penalty is required only for soft policy")
    if type(max_candidates) is not int or not 1<=max_candidates<=32:
        raise ValueError("max_candidates must be 1..32")
    if type(max_scored_spans) is not int or not 0<=max_scored_spans<=64:
        raise ValueError("max_scored_spans must be 0..64")


def soft_penalties(choices, compatible, reason, penalty):
    """A finite penalty, never candidate removal or a confidence estimate."""
    # Unavailable provenance or no compatible form supplies no useful
    # relative evidence. If all compatible, penalties are also zero.
    if reason!="predicted_features" or not compatible:
        return {}, "soft_no_discriminating_evidence"
    return {t:penalty for t in choices if t not in compatible}, "soft_features"


class HybridSelector:
    def __init__(self, *, semantic, score, parser=None, provenance=None,
                 morphology_policy="none", morphology_penalty=0.0, semantic_margin=0.0, pll_margin=0.0,
                 max_candidates=32, max_scored_spans=16, cache=None, integer_evidence=False, morphology_strategy="dependency",
                 prefill=None, score_observer=None):
        if any(not math.isfinite(v) or v<0 for v in (semantic_margin,pll_margin)):
            raise ValueError("Margins must be finite and nonnegative")
        if type(integer_evidence) is not bool:
            raise ValueError("integer_evidence must be boolean")
        self.integer_evidence=integer_evidence
        self.semantic=semantic
        self.score=score
        self.prefill=prefill
        self.score_observer=score_observer
        self.parser=parser
        self.provenance=provenance or {}
        validate_policy(morphology_policy,morphology_penalty,max_candidates,max_scored_spans)
        if morphology_strategy not in MORPHOLOGY_STRATEGIES:
            raise ValueError("Unknown morphology strategy")
        self.morphology_strategy=morphology_strategy
        self.morphology_policy=morphology_policy
        self.morphology_penalty=morphology_penalty
        self.semantic_margin=semantic_margin
        self.pll_margin=pll_margin
        self.max_candidates=max_candidates
        self.max_scored_spans=max_scored_spans
        self.rule=RuleSelector()
        self.cache={} if cache is None else cache
        self.trace=[]
        self.scored_spans=0

    def choose(self, context):
        base=self.rule.choose(context)
        span=context.span
        shape=shape_for(span.surface,span.format_locale)
        leading_zero=self.integer_evidence and bool(re.fullmatch(r"0[0-9]{1,11}",span.surface))
        if leading_zero:
            shape="integer"
        trace={"start":span.start,"end":span.end,"surface":span.surface,
               "baseline_reason":base.reason,"masked_rows":0,"morphology_policy":self.morphology_policy}
        self.trace.append(trace)

        def keep(reason):
            trace["reason"]=reason
            return replace(base,status="abstained",reason=reason,choice=None)

        def done(choice,reason):
            trace["reason"]=reason
            return replace(base,status="selected",reason=reason,choice=choice)

        if shape is None or span.semiotic_class is None or base.status=="unclassified":
            trace["reason"]="unchanged_rule_scope"
            return base
        if base.reason in ("conflicting_context_evidence","requested_interpretation_unavailable",
                           "unclassified_without_context","nonprimary_without_context"):
            trace["reason"]="unchanged_rule_guard"
            return base
        groups=candidate_groups(context,shape,base.evidence)
        if groups is None or not groups:
            trace["reason"]="unchanged_unsupported_groups"
            return base
        permitted=tuple(sorted((*groups,"KEEP")))
        record={"text":context.text,"start":span.start,"end":span.end,
                "surface":span.surface,"shape":shape}
        trace["permitted"]=permitted
        try:
            if base.evidence and len(groups)==1:
                label=next(iter(groups))
                trace["semantic_source"]="anchored_rule"
            else:
                label,reason=evidence_decision(record,permitted,defer_duration=True)
                trace["evidence_reason"]=reason
                if label is None and not base.evidence and self.integer_evidence and shape=="integer":
                    label,reason=lexical_integer_evidence(context.text,span.start,span.end)
                    if label is None and leading_zero:
                        label,reason="KEEP","leading_zero_without_context"
                    elif label is None and self.parser is not None:
                        key=("parse",context.text)
                        if key not in self.cache:
                            self.cache[key]=self.parser.parse(context.text)
                        label,reason=syntactic_integer_evidence(context.text,span.start,span.end,self.cache[key])
                    trace["integer_evidence_reason"]=reason
                    if label is not None:
                        trace["semantic_source"]="integer_evidence"
                if label is None:
                    if base.evidence:
                        return keep("hybrid_unresolved_explicit_rule")
                    key=("semantic",context.text,span.start,span.end,shape)
                    if key not in self.cache:
                        self.cache[key]=self.semantic(record)
                    scores=self.cache[key]
                    if not set(permitted)<=set(scores) or any(not math.isfinite(v) for v in scores.values()):
                        raise ValueError("Invalid semantic scores")
                    label,margin=choose_label(scores,permitted,self.semantic_margin)
                    trace["semantic_source"]="encoder"
                    trace["semantic_margin"]=margin
                else:
                    trace.setdefault("semantic_source","evidence_policy")
            trace["semantic_label"]=label
            if label=="KEEP":
                return keep("hybrid_semantic_abstention")
            if label not in groups:
                return keep("hybrid_unsupported_semantic_label")
            group=groups[label]
            choices=group["choices"]
            trace["original_candidates"]=list(choices)
            if group["limited"] or len(choices)>self.max_candidates:
                return keep("hybrid_candidate_budget")
            penalties={}
            if self.morphology_policy!="none" and label=="CARDINAL" and shape=="integer" and not leading_zero and len(choices)>1:
                key=("parse",context.text)
                if key not in self.cache:
                    self.cache[key]=self.parser.parse(context.text)
                prediction=predict_features(context.text,span.start,span.end,self.cache[key],strategy=self.morphology_strategy)
                trace["morphology"]=prediction
                compatible,reason=filter_choices(choices,self.provenance.get(span.surface),
                                                  prediction["features"])
                if self.morphology_policy=="hard":
                    choices=compatible
                else:
                    penalties,reason=soft_penalties(choices,compatible,reason,self.morphology_penalty)
                    trace["morphology_penalties"]=penalties
                trace["filter_reason"]=reason
            trace["retained_candidates"]=list(choices)
            if not choices:
                return keep("hybrid_empty_filter")
            if len(choices)==1:
                return done(next(iter(choices.values())),"hybrid_singleton")
            if self.scored_spans>=self.max_scored_spans:
                return keep("hybrid_scoring_budget")
            self.scored_spans+=1
            scored=[]
            if self.prefill is not None:
                self.prefill(self, context, choices)
            for text,choice in choices.items():
                sentence=context.text[:span.start]+text+context.text[span.end:]
                key=("pll",sentence,span.start,span.start+len(text))
                if key not in self.cache:
                    self.cache[key]=self.score(sentence,span.start,span.start+len(text))
                s=self.cache[key]
                if self.score_observer is not None:
                    self.score_observer(key, s)
                if not math.isfinite(s.pll):
                    raise ValueError("Nonfinite PLL score")
                trace["masked_rows"]+=s.tokens
                adjusted=s.pll-penalties.get(text,0.0)
                if not math.isfinite(adjusted):
                    raise ValueError("Nonfinite adjusted score")
                scored.append((adjusted,text,choice,s.pll))
            scored.sort(key=lambda x:(-x[0],x[1]))
            margin=scored[0][0]-scored[1][0]
            trace["pll_margin"]=margin
            trace["scores"]=[{"text":t,"pll":raw,"rank_score":adjusted} for adjusted,t,_,raw in scored]
            if margin<=max(self.pll_margin,1e-6):
                return keep("hybrid_pll_abstention")
            return done(scored[0][2],"hybrid_pll")
        except (ValueError,RuntimeError) as exc:
            trace["error"]=type(exc).__name__
            return keep("hybrid_provider_error")
