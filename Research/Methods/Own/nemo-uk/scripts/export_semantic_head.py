"""Train the existing semantic head once and export its numeric parameters."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from generate_context_dev import ROOT
from generate_context_dev_v02 import generate
from context_encoder import Encoder
from semantic_head import MODEL,MODEL_REV,pack,save,SemanticHead,load,assert_score_parity,SCORE_ATOL,SCORE_RTOL
from run_tests import revision,package_version


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=ROOT/".cache/semantic-head-v2.json")
    p.add_argument("--report",type=Path,default=ROOT/"outputs/semantic-head-export.json")
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--allow-download",action="store_true")
    a=p.parse_args()
    import numpy as np
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    rows=generate()
    train=[r for r in rows if r["split"]=="train"]
    t=perf_counter()
    encoder=Encoder(MODEL,MODEL_REV,a.device,16,128,not a.allow_download)
    vectors,_=encoder.encode(train,"original")
    head=make_pipeline(StandardScaler(),LogisticRegression(
        max_iter=1000,class_weight="balanced",random_state=42))
    head.fit(vectors["sentence_mean"],[r["decision"] for r in train])
    preparation=perf_counter()-t
    artifact=pack(head,revision=encoder.revision,train=train,device=encoder.device,
        versions={p:package_version(p) for p in ("torch","transformers","numpy","scikit-learn")})
    # Validate numeric serialization on all existing DEV embeddings.
    # No evaluation labels used for fitting or compatibility check.
    x,_=encoder.encode(rows,"original")
    x=x["sentence_mean"]
    reference=head.predict_log_proba(x)
    restored=SemanticHead(artifact)
    assert_score_parity(restored.predict_log_proba(x),reference)
    save(a.output,artifact)
    loaded=load(a.output)
    predicted=loaded.predict_log_proba(x)
    assert_score_parity(predicted,reference)
    report={"scope":"ARCH05B_HEAD_SERIALIZATION_PARITY","revision":revision(ROOT),
        "artifact":str(a.output),"metadata":loaded.metadata,"prepare_seconds":preparation,
        "score_atol":SCORE_ATOL,"score_rtol":SCORE_RTOL,"checked_records":len(rows),"max_abs_log_score_delta":float(np.max(np.abs(predicted-reference))),
        "argmax_matches":int(np.sum(predicted.argmax(axis=1)==reference.argmax(axis=1)))}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
