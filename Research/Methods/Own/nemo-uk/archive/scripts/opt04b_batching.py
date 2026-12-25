"""OPT-04B: equal-length cross-candidate masked-row packing.

Experimental adapter for the frozen H2d stack. No padding, no changes
to masks, score aggregation, model weights, candidate limits or ranking.
"""
from collections import defaultdict
from dataclasses import asdict, replace
import math
import re

from opt04a_projection import masked_logits


def prepare(model, request):
    text,start,end=request
    if not 0 <= start < end <= len(text):
        raise ValueError("Invalid replacement span")
    t=model.tokenizer(text,return_tensors="pt",return_offsets_mapping=True,
                      return_special_tokens_mask=True,truncation=False)
    offsets=t.pop("offset_mapping")[0].tolist()
    special=t.pop("special_tokens_mask")[0].tolist()
    original=t["input_ids"][0]
    if len(original)>min(model.max_tokens,model.tokenizer.model_max_length):
        raise ValueError("Token budget exceeded")
    positions=[i for i,((a,b),s) in enumerate(zip(offsets,special)) if not s and b>a]
    target=[j for j,i in enumerate(positions) if offsets[i][0]<end and start<offsets[i][1]]
    if not target:
        raise ValueError("No subword overlaps replacement")
    if any(original[i].item()==model.tokenizer.mask_token_id for i in positions):
        raise ValueError("Literal mask in input")
    if any(original[positions[j]].item()==model.tokenizer.unk_token_id for j in target):
        raise ValueError("Unknown replacement subword")
    if any(v.ndim!=2 or v.shape[0]!=1 or v.shape[1]!=len(original) for v in t.values()):
        raise ValueError("Unexpected tokenizer tensor shape")
    return dict(t),positions,target


def pack(jobs,batch_size):
    """Stable row order within each compatible tensor-signature bucket."""
    if not jobs or type(batch_size) is not int or batch_size<1:
        raise ValueError("Invalid packing request")
    buckets=defaultdict(list)
    for index,(t,positions,_) in enumerate(jobs):
        signature=tuple(sorted((k,tuple(v.shape),str(v.dtype)) for k,v in t.items()))
        buckets[signature].extend((index,j,pos) for j,pos in enumerate(positions))
    return [rows[i:i+batch_size] for rows in buckets.values()
            for i in range(0,len(rows),batch_size)]


class Batcher:
    def __init__(self, model, *, enabled):
        self.model=model
        self.enabled=enabled
        self.groups=self.packed_groups=self.no_gain_groups=self.fallbacks=0
        self.sequential_batches=self.packed_batches=0
        self.observer=None

    def score_many(self,requests):
        from uk_tn_runtime.mlm import aggregate_scores
        model=self.model
        jobs=[prepare(model,r) for r in requests]
        batches=pack(jobs,model.batch_size)
        separate=sum(math.ceil(len(pos)/model.batch_size) for _,pos,_ in jobs)
        if len(batches)>=separate:
            self.no_gain_groups+=1
            return None
        torch=model.torch
        values=[[None]*len(pos) for _,pos,_ in jobs]
        with torch.inference_mode():
            for chunk in batches:
                n=len(chunk)
                rows=torch.arange(n,device=model.device)
                cols=torch.tensor([pos for _,_,pos in chunk],device=model.device)
                tensors={k:torch.cat([jobs[i][0][k] for i,_,_ in chunk],dim=0).to(model.device)
                         for k in jobs[chunk[0][0]][0]}
                truth=tensors["input_ids"][rows,cols].clone()
                tensors["input_ids"][rows,cols]=model.tokenizer.mask_token_id
                logits=masked_logits(model.model,tensors,rows,cols).float()
                logp=torch.log_softmax(logits,dim=-1)[rows,truth].cpu().tolist()
                for (i,j,_),v in zip(chunk,logp,strict=True):
                    values[i][j]=v
                model.forward_batches+=1
                model.masked_rows+=n
                model.projected_positions+=n
                model.full_equivalent_positions+=n*int(tensors["input_ids"].shape[1])
                model.projected_logit_elements+=int(logits.numel())
                model.full_equivalent_logit_elements+=int(logits.numel())*int(tensors["input_ids"].shape[1])
        result=[aggregate_scores(v,job[2]) for v,job in zip(values,jobs,strict=True)]
        self.sequential_batches+=separate
        self.packed_batches+=len(batches)
        self.packed_groups+=1
        return result

    def prefill(self,selector,context,choices):
        if not self.enabled:
            return
        span=context.span
        requests=[]
        for text in choices:
            key=("pll",context.text[:span.start]+text+context.text[span.end:],
                 span.start,span.start+len(text))
            if key not in selector.cache:
                requests.append(key)
        if len(requests)<2:
            return
        self.groups+=1
        # All-or-nothing cache publication. Failed preparation or batch
        # inference falls back to the original sequential error contract.
        try:
            result=self.score_many([k[1:] for k in requests])
            if result is None:
                return
        except (ValueError,RuntimeError):
            self.fallbacks+=1
            return
        selector.cache.update(zip(requests,result,strict=True))

    def observe(self,key,score):
        if self.observer is not None:
            self.observer(key,score)

    def stats(self):
        return {k:getattr(self,k) for k in ("groups","packed_groups","no_gain_groups",
                "fallbacks","sequential_batches","packed_batches")}


def selector_type(batcher):
    from uk_tn_runtime.selector import (HybridSelector,shape_for,candidate_groups,
        evidence_decision,lexical_integer_evidence,syntactic_integer_evidence,
        choose_label,predict_features,filter_choices,soft_penalties)

    class BatchedSelector(HybridSelector):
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
                batcher.prefill(self, context, choices)
                for text,choice in choices.items():
                    sentence=context.text[:span.start]+text+context.text[span.end:]
                    key=("pll",sentence,span.start,span.start+len(text))
                    if key not in self.cache:
                        self.cache[key]=self.score(sentence,span.start,span.start+len(text))
                    s=self.cache[key]
                    batcher.observe(key, s)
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

    return BatchedSelector
