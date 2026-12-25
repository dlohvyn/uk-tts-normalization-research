"""ARCH-05B.3: shared-backbone embedding/decision parity, not a quality test."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter

from context_encoder import Encoder
from context_classifier import choose, SHAPE_LABELS
from generate_context_dev import ROOT
from generate_context_dev_v02 import generate
from mlm_resolver import LocalMLM
from semantic_head import MODEL,MODEL_REV,load,assert_score_parity,training_digest
from run_tests import revision,package_version


def parameter_inventory(*models):
    """Count distinct parameter objects, not device allocator/RSS memory."""
    unique={id(p):p for model in models for p in model.parameters()}
    return {"parameters":sum(p.numel() for p in unique.values()),
            "parameter_bytes":sum(p.numel()*p.element_size() for p in unique.values())}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--semantic-head",type=Path,default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--output",type=Path,default=ROOT/"outputs/shared-backbone.json")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    a=p.parse_args()
    import numpy as np
    head=load(a.semantic_head)
    rows=generate()
    if head.metadata["training_sha256"]!=training_digest([r for r in rows if r["split"]=="train"]):
        p.error("Semantic head was trained on a different fixture")
    separate=Encoder(MODEL,MODEL_REV,a.device,16,128,True)
    mlm=LocalMLM(MODEL,revision=MODEL_REV,device=a.device,local_files_only=True)
    if separate.revision!=mlm.revision or separate.device!=mlm.device:
        raise ValueError("Incompatible models for sharing comparison")
    samples=[("Є дві книжки.","дві"),("Працюємо з двома командами.","двома"),
             ("Час: друга година тридцять хвилин.","друга година тридцять хвилин")]
    def score_samples():
        return [asdict(mlm.score(t,t.index(s),t.index(s)+len(s))) for t,s in samples]
    before=score_samples()
    shared=Encoder.from_mlm(mlm)
    checks={}
    for mode in ("original","masked"):
        started=perf_counter()
        x,xc=separate.encode(rows,mode)
        separate_seconds=perf_counter()-started
        started=perf_counter()
        y,yc=shared.encode(rows,mode)
        shared_seconds=perf_counter()-started
        if xc!=yc:
            raise ValueError("Token coverage differs")
        pools={}
        for pool in x:
            np.testing.assert_allclose(x[pool],y[pool],rtol=1e-5,atol=1e-5)
            pools[pool]={"max_abs_delta":float(np.max(np.abs(x[pool]-y[pool])))}
        # Head trained for original sentence pooling only.
        decision_matches=None
        log_score_delta=None
        if mode=="original":
            u=head.predict_log_proba(x["sentence_mean"])
            v=head.predict_log_proba(y["sentence_mean"])
            assert_score_parity(v,u)
            decisions=[]
            for r,s,t in zip(rows,u,v,strict=True):
                mask=SHAPE_LABELS[r["shape"]]
                left=choose(dict(zip(head.classes_,map(float,s))),mask,0)[0]
                right=choose(dict(zip(head.classes_,map(float,t))),mask,0)[0]
                decisions.append(left==right)
            decision_matches=sum(decisions)
            if not all(decisions):
                raise ValueError("Shape-constrained decisions differ")
            log_score_delta=float(np.max(np.abs(u-v)))
        checks[mode]={"records":len(rows),"pools":pools,"decision_matches":decision_matches,
                      "max_abs_log_score_delta":log_score_delta,
                      "separate_seconds":separate_seconds,"shared_seconds":shared_seconds}
    after=score_samples()
    for u,v in zip(before,after,strict=True):
        for k in ("pll","mean_pll","span_mean_pll"):
            np.testing.assert_allclose(u[k],v[k],rtol=1e-6,atol=1e-5)
        if any(u[k]!=v[k] for k in ("tokens","span_tokens")):
            raise ValueError("MLM token counts changed")
    if shared.model is not mlm.model.base_model or shared.tokenizer is not mlm.tokenizer:
        raise ValueError("Backbone or tokenizer is not shared")
    result={"scope":"ARCH05B3_SHARED_BACKBONE_PARITY_DEV","revision":revision(ROOT),
        "model":MODEL,"model_revision":mlm.revision,"device":mlm.device,
        "torch":package_version("torch"),"transformers":package_version("transformers"),
        "semantic_head":head.metadata,"separate_inventory":parameter_inventory(separate.model,mlm.model),
        "shared_inventory":parameter_inventory(shared.model,mlm.model),
        "backbone_identity":True,"tokenizer_identity":True,
        "embedding_checks":checks,"mlm_before":before,"mlm_after":after,
        "load_seconds":{"separate_encoder":separate.load_seconds,"mlm":mlm.load_seconds,
                        "shared_encoder_view":shared.load_seconds},"pass":True}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
