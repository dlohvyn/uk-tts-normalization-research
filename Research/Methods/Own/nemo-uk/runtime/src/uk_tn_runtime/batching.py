"""OPT-04B: equal-length cross-candidate masked-row packing.

Experimental adapter for the frozen H2d stack. No padding, no changes
to masks, score aggregation, model weights, candidate limits or ranking.
"""
from collections import defaultdict
import math

from .mlm import masked_logits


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

    def score_many(self,requests):
        from .mlm import aggregate_scores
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

    def stats(self):
        return {k:getattr(self,k) for k in ("groups","packed_groups","no_gain_groups",
                "fallbacks","sequential_batches","packed_batches")}


